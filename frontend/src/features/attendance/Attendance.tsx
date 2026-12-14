import { useEffect, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import { Card, Feedback, LoadState } from '../../components/ui';
import { useAction } from '../../hooks/useAction';
import { api } from '../../services/api';
import type { Employee } from '../../types/domain';
import type { AttendanceException, AttendanceRecord, CorrectionRequest, ExceptionsResponse, Period } from './types';
import { displayTime, periodPath, reasonLabels, todayISO } from './types';
import { Timesheets } from './Timesheets';
import { MonthlyClose } from './MonthlyClose';
import { ConfirmAction } from './ConfirmAction';

const statuses = {
  clocked_in: 'Arrivée enregistrée', pending_review: 'À examiner', incomplete: 'Incomplet', validated: 'Validé',
};
const reviewLabels: Record<string, string> = {
  attendance_reported: 'Signalement', attendance_corrected: 'Correction',
  attendance_validated: 'Validation', attendance_reopened: 'Réouverture',
};

function localInput(value: string | null) {
  if (!value) return '';
  const date = new Date(value);
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 19);
}

type Challenge = { image: string; expires_at: string; refresh_seconds: number };

function QrDisplay() {
  const [visible, setVisible] = useState(false);
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    if (!visible) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [visible]);
  const query = useQuery({
    queryKey: ['attendance-qr'],
    enabled: visible,
    queryFn: () => api<Challenge>('/attendance/challenge', 'POST'),
    refetchInterval: query => (query.state.data?.refresh_seconds ?? 30) * 1000,
    refetchIntervalInBackground: true,
    retry: false,
  });
  const remaining = query.data ? Math.max(0, Math.ceil((Date.parse(query.data.expires_at) - now) / 1000)) : 0;
  const valid = !!query.data && remaining > 0;
  return <Card title="QR de la pharmacie">
    <button type="button" onClick={() => {
      setVisible(!visible);
      if (!visible && query.data) void query.refetch();
    }}>{visible ? 'Masquer le QR' : 'Afficher le QR'}</button>
    {visible && <>
      <LoadState pending={query.isFetching && !valid} error={query.error} />
      {valid && query.data && <div className="attendance-qr">
        <img src={query.data.image} width="260" height="260" alt="Scanner pour ouvrir le pointage PharmAssist" />
        <p role="status">QR valable encore {remaining} s. Renouvellement automatique.</p>
      </div>}
      {!valid && query.data && !query.isFetching && <p role="alert">QR expiré. <button type="button" onClick={() => void query.refetch()}>Actualiser le QR</button></p>}
    </>}
  </Card>;
}

function QrScan({ open, ready }: { open: AttendanceRecord | undefined; ready: boolean }) {
  const location = useLocation();
  const navigate = useNavigate();
  const token = new URLSearchParams(location.hash.slice(1)).get('qr');
  const action = useAction();
  return <Card title="Pointer avec le QR">
    {open && <p className="attendance-state">Présence en cours depuis {displayTime(open.clock_in_at)}.</p>}
    {token ? <div className="actions">
      <button type="button" className="primary" disabled={!ready || action.isPending} onClick={() => send(open ? 'FINISH' : 'START')}>
        {open ? 'Pointer le départ' : 'Pointer l’arrivée'}
      </button>
    </div> : <p>Scannez le QR affiché à la pharmacie avec l’appareil photo de votre téléphone.</p>}
    <Feedback error={action.error} pending={action.isPending} message={action.isSuccess ? 'Pointage enregistré.' : undefined} />
  </Card>;

  function send(event: 'START' | 'FINISH') {
    action.mutate({ path: '/attendance/events', body: {
      token, event, ...(event === 'FINISH' ? { record_id: open?.id } : {}),
    } }, { onSuccess: () => navigate({ pathname: location.pathname, search: location.search }, { replace: true }) });
  }
}

function ReportForm({ recordId }: { recordId?: number }) {
  const action = useAction();
  const [day, setDay] = useState('');
  const [shift, setShift] = useState('');
  const [reason, setReason] = useState('');
  return <details>
    <summary>{recordId ? 'Signaler un écart' : 'Signaler un pointage manquant ou hors planning'}</summary>
    <form onSubmit={event => {
      event.preventDefault();
      const target = recordId ? { record_id: recordId } : { day, planned_shift: shift || null };
      action.mutate({ path: '/attendance/reports', body: { ...target, reason: reason.trim() } },
        { onSuccess: () => setReason('') });
    }}>
      {!recordId && <>
        <label>Date du travail<input required type="date" value={day} onChange={event => setDay(event.target.value)} /></label>
        <label>Créneau prévu<select value={shift} onChange={event => setShift(event.target.value)}>
          <option value="">Hors planning</option><option value="matin">Matin</option><option value="apres_midi">Après-midi</option>
        </select></label>
      </>}
      <label>Motif<textarea required maxLength={1000} value={reason} onChange={event => setReason(event.target.value)} /></label>
      <button disabled={!reason.trim() || action.isPending}>Envoyer le signalement</button>
      <Feedback error={action.error} pending={action.isPending} message={action.isSuccess ? 'Signalement transmis.' : undefined} />
    </form>
  </details>;
}

function EmployeeCorrection({ row }: { row: AttendanceRecord }) {
  const action = useAction();
  const kind = !row.clock_in_at ? 'missing_start' : !row.clock_out_at ? 'missing_finish' : 'incorrect_times';
  const [start, setStart] = useState(localInput(row.clock_in_at));
  const [end, setEnd] = useState(localInput(row.clock_out_at));
  const [reason, setReason] = useState('');
  return <details>
    <summary>Demander une correction</summary>
    <form onSubmit={event => {
      event.preventDefault();
      if (!end || (kind !== 'missing_finish' && !start)) return;
      action.mutate({ path: '/attendance/correction-proposals', body: {
        record_id: row.id, kind, reason: reason.trim(),
        clock_in_at: kind === 'missing_finish' ? null : new Date(start).toISOString(),
        clock_out_at: new Date(end).toISOString(),
      } }, { onSuccess: () => setReason('') });
    }}>
      <p className="note">Indiquez les horaires constatés dans l'heure locale de votre appareil. Le planning ne prouve pas l'heure réelle.</p>
      {kind !== 'missing_finish' && <label>Arrivée réelle<input required type="datetime-local" step="1" value={start} onChange={event => setStart(event.target.value)} /></label>}
      <label>Départ réel<input required type="datetime-local" step="1" value={end} onChange={event => setEnd(event.target.value)} /></label>
      <label>Justification<textarea required maxLength={1000} value={reason} onChange={event => setReason(event.target.value)} /></label>
      <button disabled={!reason.trim() || action.isPending}>Envoyer la demande</button>
    </form>
    <Feedback error={action.error} pending={action.isPending} message={action.isSuccess ? 'Demande transmise.' : undefined} />
  </details>;
}

function MissingShiftCorrection({ manager, initial }: { manager: boolean; initial?: AttendanceException | null }) {
  const action = useAction();
  const [day, setDay] = useState(initial?.day ?? todayISO());
  const [shift, setShift] = useState<'matin' | 'apres_midi'>(initial?.planned_shift?.endsWith('/apres_midi') ? 'apres_midi' : 'matin');
  const [start, setStart] = useState('');
  const [end, setEnd] = useState('');
  const [reason, setReason] = useState('');
  const [employeeId, setEmployeeId] = useState(initial ? String(initial.employee_id) : '');
  const team = useQuery({ queryKey: ['employees'], enabled: manager, queryFn: () => api<Employee[]>('/employees') });
  return <details open={!!initial || undefined}>
    <summary>{manager ? 'Corriger un créneau sans pointage' : 'Demander un pointage manquant'}</summary>
    <p className="note">Créneau du planning de la semaine courante uniquement. Indiquez les horaires réellement constatés.</p>
    <form onSubmit={event => {
      event.preventDefault();
      if (!start || !end || (manager && !employeeId)) return;
      action.mutate({ path: manager ? '/attendance/corrections' : '/attendance/correction-proposals', body: {
        ...(manager ? { employee_id: Number(employeeId) } : {}), day, planned_shift: shift,
        kind: 'missing_start', clock_in_at: new Date(start).toISOString(),
        clock_out_at: new Date(end).toISOString(), reason: reason.trim(),
      } }, { onSuccess: () => { setReason(''); setStart(''); setEnd(''); } });
    }}>
      {manager && <label>Employé<select required value={employeeId} onChange={event => setEmployeeId(event.target.value)}>
        <option value="">Choisir</option>{team.data?.map(item => <option key={item.id} value={item.id}>{item.nom}</option>)}
      </select></label>}
      <label>Jour<input required type="date" value={day} onChange={event => setDay(event.target.value)} /></label>
      <label>Créneau<select value={shift} onChange={event => setShift(event.target.value as 'matin' | 'apres_midi')}>
        <option value="matin">Matin</option><option value="apres_midi">Après-midi</option>
      </select></label>
      <label>Arrivée réelle (heure locale de l'appareil)<input required type="datetime-local" step="1" value={start} onChange={event => setStart(event.target.value)} /></label>
      <label>Départ réel (heure locale de l'appareil)<input required type="datetime-local" step="1" value={end} onChange={event => setEnd(event.target.value)} /></label>
      <label>Justification<textarea required maxLength={1000} value={reason} onChange={event => setReason(event.target.value)} /></label>
      <button disabled={!reason.trim() || action.isPending}>{manager ? 'Enregistrer le pointage' : 'Envoyer la demande'}</button>
    </form>
    <Feedback error={team.error || action.error} pending={action.isPending} message={action.isSuccess ? 'Demande enregistrée.' : undefined} />
  </details>;
}

function ManualRegistration() {
  const team = useQuery({ queryKey: ['employees'], queryFn: () => api<Employee[]>('/employees') });
  const action = useAction();
  const [employeeId, setEmployeeId] = useState('');
  const [start, setStart] = useState('');
  const [end, setEnd] = useState('');
  const [reason, setReason] = useState('');
  const [confirm, setConfirm] = useState(false);
  return <details>
    <summary>Enregistrer une présence manuellement</summary>
    <form onSubmit={event => {
      event.preventDefault();
      if (!employeeId || !start || !end || !reason.trim()) return;
      setConfirm(true);
    }}>
      <label>Employé<select required value={employeeId} onChange={event => setEmployeeId(event.target.value)}>
        <option value="">Choisir</option>{team.data?.map(item => <option key={item.id} value={item.id}>{item.nom}</option>)}
      </select></label>
      <label>Arrivée réelle (heure locale de l'appareil)<input required type="datetime-local" step="1" value={start} onChange={event => setStart(event.target.value)} /></label>
      <label>Départ réel (heure locale de l'appareil)<input required type="datetime-local" step="1" value={end} onChange={event => setEnd(event.target.value)} /></label>
      <label>Justification<textarea required maxLength={1000} value={reason} onChange={event => setReason(event.target.value)} /></label>
      <button disabled={!employeeId || !reason.trim() || action.isPending}>Enregistrer</button>
    </form>
    <Feedback error={team.error || action.error} pending={action.isPending} message={action.isSuccess ? 'Présence enregistrée.' : undefined} />
    {confirm && <ConfirmAction title="Enregistrer cette présence ?" description={`${team.data?.find(item => item.id === Number(employeeId))?.nom ?? `Employé ${employeeId}`} · ${start} → ${end} · ${reason.trim()}`}
      confirmLabel="Confirmer l’enregistrement" pending={action.isPending} error={action.error} onCancel={() => setConfirm(false)}
      onConfirm={() => action.mutate({ path: '/attendance/manual', body: {
        employee_id: Number(employeeId), clock_in_at: new Date(start).toISOString(), clock_out_at: new Date(end).toISOString(), reason: reason.trim(),
      } }, { onSuccess: () => { setStart(''); setEnd(''); setReason(''); setConfirm(false); } })} />}
  </details>;
}

function CorrectionDecision({ proposal }: { proposal: CorrectionRequest }) {
  const action = useAction();
  const [reason, setReason] = useState('');
  const [decision, setDecision] = useState<'approve' | 'reject' | null>(null);
  return <article className="list-item">
    <h3>Demande #{proposal.id} · employé #{proposal.employee_id} · {proposal.day}</h3>
    <p>{proposal.kind} · proposé : {displayTime(proposal.clock_in_at)} → {displayTime(proposal.clock_out_at)}</p>
    <p>Motif salarié : {proposal.reason} · état : {proposal.status}</p>
    {proposal.status === 'pending' ? <form onSubmit={event => event.preventDefault()}>
      <label>Motif de décision<textarea required maxLength={1000} value={reason} onChange={event => setReason(event.target.value)} /></label>
      <div className="actions">
        {(['approve', 'reject'] as const).map(choice => <button key={choice} type="button" disabled={!reason.trim() || action.isPending}
          onClick={() => setDecision(choice)}>{choice === 'approve' ? 'Approuver' : 'Rejeter'}</button>)}
      </div>
    </form> : <p>Décision : {proposal.decision_reason} · {displayTime(proposal.decided_at)}</p>}
    <Feedback error={action.error} pending={action.isPending} />
    {decision && <ConfirmAction title={decision === 'approve' ? 'Approuver la correction ?' : 'Rejeter la correction ?'}
      description={`Demande ${proposal.id}, employé ${proposal.employee_id}, ${proposal.day}. Motif : ${reason.trim()}`}
      confirmLabel={decision === 'approve' ? 'Confirmer l’approbation' : 'Confirmer le rejet'} pending={action.isPending} error={action.error}
      onCancel={() => setDecision(null)} onConfirm={() => action.mutate({ path: `/attendance/correction-proposals/${proposal.id}/${decision}`, body: { reason: reason.trim() } },
        { onSuccess: () => { setReason(''); setDecision(null); } })} />}
  </article>;
}

function ManagerReview({ row }: { row: AttendanceRecord }) {
  const action = useAction();
  const [start, setStart] = useState(localInput(row.clock_in_at));
  const [end, setEnd] = useState(localInput(row.clock_out_at));
  const [reason, setReason] = useState('');
  const validated = row.status === 'validated';
  const base = `/attendance/${row.id}`;
  const motive = <label>Motif obligatoire<textarea required maxLength={1000} value={reason} onChange={event => setReason(event.target.value)} /></label>;
  return <>
    <details>
      <summary>{validated ? 'Rouvrir le pointage' : 'Corriger le pointage'}</summary>
      <form onSubmit={event => {
        event.preventDefault();
        const body = { reason: reason.trim() };
        if (validated) action.mutate({ path: base + '/reopen', body }, { onSuccess: () => setReason('') });
        else if (start && end) action.mutate({ path: base + '/correct', body: {
          ...body, clock_in_at: new Date(start).toISOString(), clock_out_at: new Date(end).toISOString(),
        } }, { onSuccess: () => setReason('') });
      }}>
        {!validated && <>
          <label>Arrivée (heure locale de l'appareil)<input type="datetime-local" required step="1" value={start} onChange={event => setStart(event.target.value)} /></label>
          <label>Départ (heure locale de l'appareil)<input type="datetime-local" required step="1" value={end} onChange={event => setEnd(event.target.value)} /></label>
        </>}
        {motive}
        <button disabled={!reason.trim() || action.isPending}>{validated ? 'Confirmer la réouverture' : 'Enregistrer la correction'}</button>
      </form>
    </details>
    {row.status === 'pending_review' && <button type="button" disabled={action.isPending} onClick={() => action.mutate({ path: base + '/validate' })}>Valider le pointage</button>}
    <Feedback error={action.error} pending={action.isPending} />
  </>;
}

function AttendanceItem({ row, manager, reasons }: { row: AttendanceRecord; manager: boolean; reasons?: string[] }) {
  const reviewReasons = reasons ?? row.anomalies;
  return <article className="list-item">
    <h3>{row.day} · {row.employee} <span className={`attendance-badge status-${row.status}`}>{statuses[row.status]}</span></h3>
    <p>Prévu : {row.planned_shift ? `${displayTime(row.planned_start)} → ${displayTime(row.planned_end)}` : 'Hors planning'}</p>
    <p>Arrivée : {displayTime(row.clock_in_at)} · Départ : {displayTime(row.clock_out_at)}</p>
    {(row.original_clock_in_at || row.original_clock_out_at)
      && (row.original_clock_in_at !== row.clock_in_at || row.original_clock_out_at !== row.clock_out_at)
      && <p>QR initial : {displayTime(row.original_clock_in_at)} → {displayTime(row.original_clock_out_at)}</p>}
    {row.elapsed_minutes !== null && <p>Présence écoulée : {row.elapsed_minutes} min{row.variance_minutes !== null
      && ` · Écart de durée : ${row.variance_minutes > 0 ? '+' : ''}${row.variance_minutes} min`}</p>}
    {!!reviewReasons.length && <div className="attendance-reasons" aria-label="Motifs de vérification">{reviewReasons.map(key => <span className="attendance-badge warning" key={key}>{reasonLabels[key] ?? key}</span>)}</div>}
    {!!row.history.length && <details>
      <summary>Historique des décisions et corrections</summary>
      {row.history.map((entry, index) => <div key={index}>
        <p>{displayTime(entry.at)} · {reviewLabels[entry.action]}{entry.reason && ` · ${entry.reason}`}</p>
        {entry.action === 'attendance_corrected' && <small>
          {displayTime(entry.before?.clock_in_at ?? null)} → {displayTime(entry.before?.clock_out_at ?? null)}
          {' / '}{displayTime(entry.after?.clock_in_at ?? null)} → {displayTime(entry.after?.clock_out_at ?? null)}
        </small>}
      </div>)}
    </details>}
    {manager ? row.status !== 'clocked_in' && <ManagerReview key={`${row.clock_in_at}/${row.clock_out_at}/${row.status}`} row={row} />
      : <><ReportForm recordId={row.id} />{row.status !== 'clocked_in' && <EmployeeCorrection key={`${row.id}-${row.status}`} row={row} />}</>}
  </article>;
}

function ManagerFollowup({ records, pending, error }: { records: AttendanceRecord[]; pending: boolean; error: Error | null }) {
  const [params, setParams] = useSearchParams();
  const period: Period = params.get('period') === 'day' || params.get('period') === 'month' ? params.get('period') as Period : 'week';
  const day = params.get('date') || todayISO();
  const filter = params.get('filter') === 'all' || params.get('filter') === 'normal' ? params.get('filter') as 'all' | 'normal' : 'unusual';
  const employeeId = params.get('employee') || '';
  const update = (key: string, value: string) => setParams(current => { const next = new URLSearchParams(current); if (value) next.set(key, value); else next.delete(key); return next; });
  const [pendingOnly, setPendingOnly] = useState(true);
  const [missingTarget, setMissingTarget] = useState<AttendanceException | null>(null);
  const bulk = useAction();
  const [confirmBulk, setConfirmBulk] = useState(false);
  const exceptions = useQuery({ queryKey: ['attendance-exceptions', period, day],
    queryFn: () => api<ExceptionsResponse>(periodPath('exceptions', period, day)), refetchInterval: 60000 });
  const requests = useQuery({ queryKey: ['attendance-correction-requests'],
    queryFn: () => api<{ proposals: CorrectionRequest[] }>('/attendance/correction-requests') });
  const team = useQuery({ queryKey: ['employees'], queryFn: () => api<Employee[]>('/employees') });
  const reasons = new Map((exceptions.data?.exceptions ?? []).filter(item => item.attendance_id != null)
    .map(item => [item.attendance_id, item.reasons] as const));
  const scoped = records.filter(row => !exceptions.data || (row.day >= exceptions.data.period_start && row.day < exceptions.data.period_end)
    || reasons.has(row.id));
  const visible = scoped.filter(row => (!employeeId || row.employee_id === Number(employeeId)) && (
    filter === 'all' || (filter === 'unusual') === !!(reasons.get(row.id)?.length ?? row.anomalies.length)));
  const missing = (exceptions.data?.exceptions ?? []).filter(item => item.attendance_id === null
    && (!employeeId || item.employee_id === Number(employeeId)));
  const staff = team.data?.map(item => [item.id, item.nom] as const)
    ?? [...new Map(records.map(row => [row.employee_id, row.employee])).entries()];
  const current = records.filter(row => row.status === 'clocked_in');
  const month = day.slice(0, 7) + '-01';
  const aiPrompt = `Analyse les pointages inhabituels de la période ${period} contenant le ${day}${employeeId ? ` pour l'employé #${employeeId}` : ''}. Consulte les pointages, le planning, les absences approuvées et les demandes de correction. Résume sans modifier les données.`;
  return <>
    <Card title="Présence actuelle">
      <p>{current.length} salarié{current.length > 1 ? 's' : ''} en cours de travail.</p>
      {current.map(row => <p key={row.id}>{row.employee} · depuis {displayTime(row.clock_in_at)}</p>)}
    </Card>
    <div className="attendance-overview" aria-label="Résumé du pointage">
      <div><strong>{(exceptions.data?.exceptions ?? []).length}</strong><span>À vérifier</span></div>
      <div><strong>{current.length}</strong><span>Présents</span></div>
      <div><strong>{missing.length}</strong><span>Présences manquantes</span></div>
      <div><strong>{(requests.data?.proposals ?? []).filter(item => item.status === 'pending').length}</strong><span>Corrections en attente</span></div>
    </div>
    <Card title="Suivi du pointage">
      <div className="attendance-controls">
        <label>Période<select value={period} onChange={event => update('period', event.target.value)}>
          <option value="day">Jour</option><option value="week">Semaine</option><option value="month">Mois</option>
        </select></label>
        <label>Date<input type="date" value={day} onChange={event => update('date', event.target.value)} /></label>
        <label>Employé<select value={employeeId} onChange={event => update('employee', event.target.value)}>
          <option value="">Toute l'équipe</option>{staff.map(([id, name]) => <option key={id} value={id}>{name}</option>)}
        </select></label>
        <label>Filtre<select value={filter} onChange={event => update('filter', event.target.value)}>
          <option value="unusual">À vérifier</option><option value="normal">Normaux</option><option value="all">Tous</option>
        </select></label>
      </div>
      <div className="actions">
        <button type="button" disabled={bulk.isPending} onClick={() => setConfirmBulk(true)}>
          Valider les pointages normaux du mois
        </button>
        <Link className="button" to={`/chat?prompt=${encodeURIComponent(aiPrompt)}`}>Analyser les pointages inhabituels avec l’agent</Link>
        <Link className="button" to={`/chat?prompt=${encodeURIComponent(`Consulte les demandes de correction et les pointages inhabituels autour du ${day}. Prépare seulement les corrections dont les horaires réels et motifs sont fournis. N'invente aucun horaire.`)}`}>
          Préparer les corrections avec l’agent
        </Link>
      </div>
      <Feedback error={bulk.error} pending={bulk.isPending} message={bulk.isSuccess ? 'Pointages normaux validés.' : undefined} />
      {confirmBulk && <ConfirmAction title="Valider les pointages normaux ?" description={`Mois ${month}. Seuls les pointages normaux éligibles seront validés.`}
        confirmLabel="Confirmer la validation" pending={bulk.isPending} error={bulk.error} onCancel={() => setConfirmBulk(false)}
        onConfirm={() => bulk.mutate({ path: `/attendance/months/${month}/validate-normal` }, { onSuccess: () => setConfirmBulk(false) })} />}
      <LoadState pending={pending || exceptions.isPending} error={error || exceptions.error} />
      {exceptions.data && <p className="note">Du {exceptions.data.period_start} au {exceptions.data.period_end} (fin exclue) · {exceptions.data.timezone}</p>}
      {filter !== 'normal' && missing.map(item => <article className="notice orange" key={`${item.employee_id}-${item.planned_shift}`}>
        <strong>Présence attendue sans pointage · {item.employee} · {item.day}</strong>
        <p>{displayTime(item.planned_start)} → {displayTime(item.planned_end)} · {item.reasons.map(key => reasonLabels[key] ?? key).join(', ')}</p>
        <button type="button" onClick={() => setMissingTarget(item)}>Corriger ce créneau</button>
      </article>)}
      {!visible.length && !missing.length && <p>Aucun pointage dans ce filtre.</p>}
      {visible.map(row => <AttendanceItem key={row.id} row={row} manager reasons={reasons.get(row.id)} />)}
      <div className="attendance-tools"><ManualRegistration /><MissingShiftCorrection key={`${missingTarget?.employee_id}-${missingTarget?.planned_shift}`} manager initial={missingTarget} /></div>
    </Card>
    <Card title="Demandes de correction">
      <label className="attendance-inline-check"><input type="checkbox" checked={pendingOnly} onChange={event => setPendingOnly(event.target.checked)} /> En attente uniquement</label>
      <LoadState pending={requests.isPending} error={requests.error} />
      {(requests.data?.proposals ?? []).filter(item => !pendingOnly || item.status === 'pending').map(item => <CorrectionDecision key={item.id} proposal={item} />)}
      {requests.data && !(requests.data.proposals ?? []).filter(item => !pendingOnly || item.status === 'pending').length && <p>Aucune demande dans ce filtre.</p>}
    </Card>
  </>;
}

function EmployeeRequests() {
  const requests = useQuery({ queryKey: ['attendance-correction-requests'],
    queryFn: () => api<{ proposals: CorrectionRequest[] }>('/attendance/correction-requests') });
  return <Card title="Mes demandes de correction">
    <LoadState pending={requests.isPending} error={requests.error} />
    {requests.data && !(requests.data.proposals ?? []).length && <p>Aucune demande de correction.</p>}
    {(requests.data?.proposals ?? []).map(item => <article className="list-item" key={item.id}>
      <strong>{item.day} · {item.status === 'pending' ? 'En attente' : item.status === 'approved' ? 'Approuvée' : 'Rejetée'}</strong>
      <p>{displayTime(item.clock_in_at)} → {displayTime(item.clock_out_at)} · {item.reason}</p>
      {item.decision_reason && <p>Décision : {item.decision_reason} · {displayTime(item.decided_at)}</p>}
    </article>)}
  </Card>;
}

export function Attendance({ manager }: { manager: boolean }) {
  const [params, setParams] = useSearchParams();
  const allowed = manager ? ['qr', 'followup', 'timesheets', 'closing'] : ['pointage', 'timesheets'];
  const tab = allowed.includes(params.get('view') ?? '') ? params.get('view') : manager ? 'followup' : 'pointage';
  const list = useQuery({ queryKey: ['attendance'], queryFn: () => api<{ records: AttendanceRecord[] }>('/attendance'),
    refetchInterval: 30000 });
  const records = list.data?.records ?? [];
  const tabs = manager ? [
    ['qr', 'Pointage QR'], ['followup', 'Suivi du pointage'], ['timesheets', 'Feuilles de temps'], ['closing', 'Clôture mensuelle'],
  ] as const : [['pointage', 'Pointage et historique'], ['timesheets', 'Mes feuilles de temps']] as const;
  return <section className="attendance-workspace">
    <h1>{manager ? 'Pointage et temps de travail' : 'Mes pointages'}</h1>
    <nav className="attendance-tabs" aria-label="Vues du pointage">
      {tabs.map(([id, label]) => <button type="button" key={id} aria-current={tab === id ? 'page' : undefined}
        onClick={() => setParams(current => { const next = new URLSearchParams(current); next.set('view', id); return next; })}>{label}</button>)}
    </nav>
    {tab === 'qr' && manager && <QrDisplay />}
    {tab === 'followup' && manager && <ManagerFollowup records={records} pending={list.isPending} error={list.error} />}
    {tab === 'timesheets' && <Timesheets manager={manager} />}
    {tab === 'closing' && manager && <MonthlyClose />}
    {tab === 'pointage' && !manager && <>
      <QrScan open={records.find(row => row.clock_in_at && !row.clock_out_at)} ready={list.isSuccess} />
      <Card title="Signaler ou demander une correction"><ReportForm /><MissingShiftCorrection manager={false} /></Card>
      <Card title="Historique de présence">
        <p className="note">La durée affichée est le temps écoulé entre l'arrivée et le départ.</p>
        <LoadState pending={list.isPending} error={list.error} />
        {list.data && !records.length && <p>Aucun pointage à afficher.</p>}
        {records.map(row => <AttendanceItem key={row.id} row={row} manager={false} />)}
      </Card>
      <EmployeeRequests />
    </>}
  </section>;
}
