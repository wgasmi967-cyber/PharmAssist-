import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { Card, Feedback, LoadState } from '../../components/ui';
import { useAction } from '../../hooks/useAction';
import { api } from '../../services/api';
import type { FinalizedMonth, MonthStatus } from './types';
import { displayTime, formatSeconds, issueLabels, monthISO, todayISO } from './types';

export function MonthlyClose() {
  const [month, setMonth] = useState(monthISO(true));
  const [selected, setSelected] = useState<number[]>([]);
  const [reason, setReason] = useState('');
  const [version, setVersion] = useState<number | null>(null);
  const action = useAction();
  const status = useQuery({
    queryKey: ['attendance-month-status', month],
    queryFn: () => api<MonthStatus>(`/attendance/months/${month}`),
  });
  const closing = status.data?.closing;
  const activeClose = !!closing && !closing.reopened_at;
  const ended = month < todayISO().slice(0, 7) + '-01';
  const finalized = useQuery({
    queryKey: ['attendance-finalized', month, version], enabled: !!closing,
    queryFn: () => api<FinalizedMonth>(`/attendance/months/${month}/finalized${version ? `?version=${version}` : ''}`),
  });
  const items = status.data?.employees ?? [];
  const ready = items.length > 0 && items.every(item => item.validated && item.issues.length === 0);
  return <>
    <Card title="Clôture mensuelle">
      <div className="attendance-controls">
        <label>Mois<input type="month" value={month.slice(0, 7)} onChange={event => {
          setMonth(event.target.value + '-01'); setSelected([]); setVersion(null);
        }} /></label>
      </div>
      <p className="note">Les relevés individuels doivent être validés après résolution des points à vérifier. La clôture conserve une version historique des résultats.</p>
      <Link className="button" to={`/chat?prompt=${encodeURIComponent(`Vérifie l'état de clôture des pointages du mois ${month}. Liste les problèmes à résoudre et prépare une clôture seulement si toutes les validations sont à jour. Ne l'exécute pas sans confirmation.`)}`}>
        Vérifier la clôture avec l’agent
      </Link>
      <LoadState pending={status.isPending} error={status.error} />
      {status.data && <>
        <p>{activeClose ? `Clôturé · version ${closing?.version} · ${displayTime(closing?.closed_at)}`
          : closing ? `Rouvert · dernière version ${closing.version}` : ended ? 'Mois à préparer' : 'Mois en cours'}</p>
        <div className="actions">
          <button type="button" disabled={activeClose || action.isPending} onClick={() => action.mutate({ path: `/attendance/months/${month}/validate-normal` })}>
            Valider les pointages normaux
          </button>
          <button type="button" disabled={!selected.length || !ended || activeClose || action.isPending} onClick={() => action.mutate({
            path: `/attendance/months/${month}/validate`, body: { employee_ids: selected },
          }, { onSuccess: () => setSelected([]) })}>Valider la sélection ({selected.length})</button>
          <button type="button" className="primary" disabled={!ended || !ready || activeClose || action.isPending}
            onClick={() => action.mutate({ path: `/attendance/months/${month}/close` })}>Clôturer le mois</button>
        </div>
        {!ended && <p className="note">Validation mensuelle et clôture disponibles après la fin du mois.</p>}
        <div className="table-scroll"><table><thead><tr><th>Sélection</th><th>Employé</th><th>Réel</th><th>Approuvé</th><th>État</th><th>À résoudre</th></tr></thead><tbody>
          {items.map(item => <tr key={item.employee_id}>
            <td><input type="checkbox" aria-label={`Sélectionner ${item.timesheet.employee}`} checked={selected.includes(item.employee_id)}
              disabled={activeClose || !ended || !!item.issues.length} onChange={event => setSelected(current => event.target.checked
                ? [...current, item.employee_id] : current.filter(id => id !== item.employee_id))} /></td>
            <td>{item.timesheet.employee}</td><td>{formatSeconds(item.timesheet.actual_seconds)}</td>
            <td>{formatSeconds(item.timesheet.approved_additional_seconds)}</td>
            <td>{item.validated ? 'Validé' : 'À valider'}</td>
            <td>{item.issues.length ? item.issues.map(issue => issueLabels[issue] ?? issue).join(', ') : 'Aucun'}</td>
          </tr>)}
        </tbody></table></div>
        {activeClose && <form onSubmit={event => {
          event.preventDefault();
          if (reason.trim()) action.mutate({ path: `/attendance/months/${month}/reopen`, body: { reason: reason.trim() } },
            { onSuccess: () => { setReason(''); setSelected([]); } });
        }}>
          <label>Motif de réouverture<textarea required maxLength={1000} value={reason} onChange={event => setReason(event.target.value)} /></label>
          <button type="submit" disabled={!reason.trim() || action.isPending}>Rouvrir le mois</button>
        </form>}
      </>}
      <Feedback error={action.error} pending={action.isPending} message={action.isSuccess ? 'Opération enregistrée. État actualisé.' : undefined} />
    </Card>
    {closing && <Card title="Résultat finalisé">
      <div className="attendance-controls"><label>Version<select value={version ?? closing.version} onChange={event => setVersion(Number(event.target.value))}>
        {Array.from({ length: closing.version }, (_, index) => index + 1).map(item => <option key={item} value={item}>{item}</option>)}
      </select></label></div>
      <LoadState pending={finalized.isPending} error={finalized.error} />
      {finalized.data && <>
        <p>Version {finalized.data.version} · clôturée le {displayTime(finalized.data.closed_at)}{finalized.data.reopened_at && ` · rouverte le ${displayTime(finalized.data.reopened_at)}`}</p>
        {finalized.data.employees.map(item => <details key={item.employee_id} className="attendance-snapshot">
          <summary>{item.timesheet.employee} · {formatSeconds(item.timesheet.actual_seconds)} réelles · {formatSeconds(item.timesheet.approved_additional_seconds)} approuvées</summary>
          <p>Planifié : {formatSeconds(item.timesheet.planned_seconds)} · Absences approuvées : {item.timesheet.approved_absences.length} · validation : {displayTime(item.validated_at)}</p>
          {item.sessions.map(row => <p key={row.id}>#{row.id} · {row.day} · {displayTime(row.clock_in_at)} → {displayTime(row.clock_out_at)}
            {(row.original_clock_in_at || row.original_clock_out_at) && ` · QR initial : ${displayTime(row.original_clock_in_at)} → ${displayTime(row.original_clock_out_at)}`}</p>)}
        </details>)}
      </>}
    </Card>}
  </>;
}
