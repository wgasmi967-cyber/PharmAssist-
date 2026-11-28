import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { useLocation, useNavigate } from 'react-router-dom';
import { Card, Feedback, LoadState } from '../../components/ui';
import { useAction } from '../../hooks/useAction';
import { api } from '../../services/api';

const statuses = {
  clocked_in: 'Arrivée enregistrée', pending_review: 'À examiner', incomplete: 'Incomplet', validated: 'Validé',
};
const anomalies: Record<string, string> = {
  unscheduled: 'Hors planning', missing_start: 'Arrivée manquante', missing_finish: 'Départ manquant',
  early_arrival: 'Arrivée en avance', late_arrival: 'Arrivée tardive',
  early_departure: 'Départ anticipé', late_departure: 'Départ tardif',
  reported_discrepancy: 'Écart signalé par l’employé',
};
const reviewLabels: Record<string, string> = {
  attendance_reported: 'Signalement', attendance_corrected: 'Correction',
  attendance_validated: 'Validation', attendance_reopened: 'Réouverture',
};

type Actual = { clock_in_at: string | null; clock_out_at: string | null };
type Review = { action: string; at: string; reason?: string; before?: Partial<Actual>; after?: Partial<Actual> };
type AttendanceRecord = Actual & {
  id: number; employee: string; day: string; planned_shift: string | null;
  planned_start: string | null; planned_end: string | null;
  elapsed_minutes: number | null; variance_minutes: number | null;
  status: keyof typeof statuses; anomalies: string[]; history: Review[];
};

const displayTime = (value: string | null) => value ? new Date(value).toLocaleString('fr-FR') : '—';

function utcInput(value: string | null) {
  return value ? new Date(value).toISOString().slice(0, 19) : '';
}

type Challenge = { image: string; expires_at: string; refresh_seconds: number };

function QrDisplay() {
  const [visible, setVisible] = useState(false);
  const query = useQuery({
    queryKey: ['attendance-qr'],
    enabled: visible,
    queryFn: () => api<Challenge>('/attendance/challenge', 'POST'),
    refetchInterval: query => (query.state.data?.refresh_seconds ?? 30) * 1000,
    refetchIntervalInBackground: true,
    retry: false,
  });
  const valid = query.data && Date.parse(query.data.expires_at) > Date.now();
  return <Card title="QR de la pharmacie">
    <button type="button" onClick={() => {
      setVisible(!visible);
      if (!visible && query.data) void query.refetch();
    }}>{visible ? 'Masquer le QR' : 'Afficher le QR'}</button>
    {visible && <>
      <LoadState pending={query.isFetching && !valid} error={query.error} />
      {valid && query.data && <div className="attendance-qr">
        <img src={query.data.image} width="260" height="260" alt="Scanner pour ouvrir le pointage PharmAssist" />
        <p>Valable jusqu’au {displayTime(query.data.expires_at)}. Renouvellement automatique.</p>
      </div>}
    </>}
  </Card>;
}

function QrScan({ open, ready }: { open: AttendanceRecord | undefined; ready: boolean }) {
  const location = useLocation();
  const navigate = useNavigate();
  const token = new URLSearchParams(location.hash.slice(1)).get('qr');
  const action = useAction();
  return <Card title="Pointer avec le QR">
    {token ? <div className="actions">
      <button type="button" className="primary" disabled={!ready || !!open || action.isPending} onClick={() => send('START')}>
        Pointer l’arrivée
      </button>
      <button type="button" className="primary" disabled={!ready || !open || action.isPending} onClick={() => send('FINISH')}>
        Pointer le départ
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

function ManagerReview({ row }: { row: AttendanceRecord }) {
  const action = useAction();
  const [start, setStart] = useState(utcInput(row.clock_in_at));
  const [end, setEnd] = useState(utcInput(row.clock_out_at));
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
          ...body, clock_in_at: new Date(start + 'Z').toISOString(), clock_out_at: new Date(end + 'Z').toISOString(),
        } }, { onSuccess: () => setReason('') });
      }}>
        {!validated && <>
          <label>Arrivée (UTC)<input type="datetime-local" required step="1" value={start} onChange={event => setStart(event.target.value)} /></label>
          <label>Départ (UTC)<input type="datetime-local" required step="1" value={end} onChange={event => setEnd(event.target.value)} /></label>
        </>}
        {motive}
        <button disabled={!reason.trim() || action.isPending}>{validated ? 'Confirmer la réouverture' : 'Enregistrer la correction'}</button>
      </form>
    </details>
    {row.status === 'pending_review' && <button type="button" disabled={action.isPending} onClick={() => action.mutate({ path: base + '/validate' })}>Valider le pointage</button>}
    <Feedback error={action.error} pending={action.isPending} />
  </>;
}

function AttendanceItem({ row, manager }: { row: AttendanceRecord; manager: boolean }) {
  return <article className="list-item">
    <h3>{row.day} · {row.employee} · {statuses[row.status]}</h3>
    <p>Prévu : {row.planned_shift ? `${displayTime(row.planned_start)} → ${displayTime(row.planned_end)}` : 'Hors planning'}</p>
    <p>Arrivée : {displayTime(row.clock_in_at)} · Départ : {displayTime(row.clock_out_at)}</p>
    {row.elapsed_minutes !== null && <p>Présence écoulée : {row.elapsed_minutes} min{row.variance_minutes !== null
      && ` · Écart de durée : ${row.variance_minutes > 0 ? '+' : ''}${row.variance_minutes} min`}</p>}
    {!!row.anomalies.length && <p>Écarts : {row.anomalies.map(key => anomalies[key] ?? key).join(', ')}</p>}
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
      : <ReportForm recordId={row.id} />}
  </article>;
}

export function Attendance({ manager }: { manager: boolean }) {
  const [anomaliesOnly, setAnomaliesOnly] = useState(false);
  const list = useQuery({ queryKey: ['attendance'], queryFn: () => api<{ records: AttendanceRecord[] }>('/attendance') });
  const records = list.data?.records ?? [];
  const visible = anomaliesOnly ? records.filter(row => row.anomalies.length) : records;
  return <>
    <h1>{manager ? 'Suivi des présences' : 'Mes pointages'}</h1>
    {manager ? <QrDisplay /> : <>
      <QrScan open={records.find(row => row.clock_in_at && !row.clock_out_at)} ready={list.isSuccess} />
      <Card title="Signalement"><ReportForm /></Card>
    </>}
    <Card title={manager ? 'Pointages et anomalies' : 'Historique de présence'}>
      <p className="note">La durée affichée est le temps écoulé entre l’arrivée et le départ.</p>
      {manager && <button type="button" aria-pressed={anomaliesOnly} onClick={() => setAnomaliesOnly(!anomaliesOnly)}>
        Afficher les anomalies uniquement
      </button>}
      <LoadState pending={list.isPending} error={list.error} />
      {list.data && !visible.length && <p>Aucun pointage à afficher.</p>}
      {visible.map(row => <AttendanceItem key={row.id} row={row} manager={manager} />)}
    </Card>
  </>;
}
