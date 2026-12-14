import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link, useSearchParams } from 'react-router-dom';
import { Card, Feedback, LoadState } from '../../components/ui';
import { useAction } from '../../hooks/useAction';
import { api } from '../../services/api';
import type { AttendanceRecord, AdditionalDecision, EmployeeTimesheet, Period, TimesheetsResponse } from './types';
import { displayTime, formatSeconds, periodPath, todayISO } from './types';

function AdditionalHoursReview({ employeeId, day }: { employeeId: number; day: string }) {
  const action = useAction();
  const [minutes, setMinutes] = useState('0');
  const [reason, setReason] = useState('');
  const daily = useQuery({
    queryKey: ['attendance-timesheet-day', employeeId, day],
    queryFn: () => api<TimesheetsResponse>(periodPath('timesheets', 'day', day, employeeId)),
  });
  const sheet = daily.data?.employees[0];
  const eligible = sheet?.positive_difference_seconds ?? 0;
  const ready = !!sheet && eligible > 0 && !sheet.open_count && !sheet.incomplete_count && !sheet.pending_count;
  const approved = Math.round(Number(minutes) * 60);
  const valid = minutes.trim().length > 0 && Number.isFinite(approved) && approved >= 0
    && approved <= eligible && reason.trim().length > 0;
  return <Card title="Décision sur les heures additionnelles">
    <p className="note">Choisissez un jour avec un écart positif vérifié. L'écart ne classe pas automatiquement les heures en heures supplémentaires payables.</p>
    <LoadState pending={daily.isPending} error={daily.error} />
    {sheet && <>
      <p>Jour {day} · Écart positif : {formatSeconds(sheet.positive_difference_seconds)} · Déjà approuvé : {formatSeconds(sheet.approved_additional_seconds)}</p>
      {(sheet.open_count || sheet.incomplete_count || sheet.pending_count) > 0 && <p className="error">Pointage incomplet ou non revu. Décision indisponible.</p>}
      {sheet.positive_difference_seconds == null && <p>Planning historique indisponible. Durée additionnelle non établie.</p>}
      {!!sheet.additional_hours.length && <details><summary>Historique des décisions du jour</summary>
        {sheet.additional_hours.map(item => <p key={item.id}>{formatSeconds(item.approved_seconds)} approuvées · {item.current ? 'Décision courante' : 'À revoir'} · {item.reason}</p>)}
      </details>}
      <form onSubmit={event => {
        event.preventDefault();
        if (!ready || !valid) return;
        action.mutate({ path: '/attendance/additional-hours', body: {
          employee_id: employeeId, day, approved_seconds: approved, reason: reason.trim(),
        } }, { onSuccess: () => setReason('') });
      }}>
        <label>Durée approuvée (minutes, décimales possibles)
          <input type="number" min="0" step="0.01" value={minutes} onChange={event => setMinutes(event.target.value)} />
        </label>
        <label>Justification<textarea required maxLength={1000} value={reason} onChange={event => setReason(event.target.value)} /></label>
        <button type="submit" disabled={!ready || !valid || action.isPending}>Enregistrer la décision</button>
      </form>
      <Feedback error={action.error} pending={action.isPending} message={action.isSuccess ? 'Décision enregistrée.' : undefined} />
    </>}
  </Card>;
}

function SheetDetails({ sheet, manager, initialDay }: { sheet: EmployeeTimesheet; manager: boolean; initialDay: string }) {
  const [reviewDay, setReviewDay] = useState(initialDay);
  const decisions = useQuery({ queryKey: ['attendance-additional-hours', sheet.employee_id],
    queryFn: () => api<{ decisions: AdditionalDecision[] }>(`/attendance/additional-hours?employee_id=${sheet.employee_id}`) });
  const records = useQuery({
    queryKey: ['attendance-timesheet-records'], enabled: sheet.attendance_ids.length > 0,
    queryFn: () => api<{ records: AttendanceRecord[] }>('/attendance'),
  });
  const contributing = records.data?.records.filter(row => sheet.attendance_ids.includes(row.id)) ?? [];
  return <div className="attendance-sheet-detail">
    <h3>Détail · {sheet.employee}</h3>
    <dl className="attendance-facts">
      <div><dt>Contractuel</dt><dd>Référence historique indisponible</dd></div>
      <div><dt>Planifié</dt><dd>{formatSeconds(sheet.planned_seconds)} · {sheet.planned_reference}</dd></div>
      <div><dt>Réel</dt><dd>{formatSeconds(sheet.actual_seconds)}</dd></div>
      <div><dt>Écart positif / négatif</dt><dd>{formatSeconds(sheet.positive_difference_seconds)} / {formatSeconds(sheet.negative_difference_seconds)}</dd></div>
      <div><dt>Durée additionnelle approuvée</dt><dd>{formatSeconds(sheet.approved_additional_seconds)}</dd></div>
      <div><dt>À revoir</dt><dd>{sheet.pending_count + sheet.incomplete_count + sheet.open_count + sheet.missing_shift_count}</dd></div>
    </dl>
    {!!sheet.approved_absences.length && <div><strong>Absences approuvées</strong><ul>
      {sheet.approved_absences.map(item => <li key={`${item.date}-${item.type}`}>{item.date} · {item.type}</li>)}
    </ul></div>}
    <details><summary>Historique des décisions sur les heures additionnelles</summary>
      <LoadState pending={decisions.isPending} error={decisions.error} />
      {decisions.data && !decisions.data.decisions.length && <p>Aucune décision enregistrée.</p>}
      {decisions.data?.decisions.map((item: AdditionalDecision) => <p key={item.id}>{item.day} · {formatSeconds(item.approved_seconds)} / {formatSeconds(item.eligible_seconds)} · {item.superseded_at ? 'Remplacée' : item.current ? 'Courante' : 'À revoir'} · {item.reason}</p>)}
    </details>
    <h3>Pointages pris en compte</h3>
    <LoadState pending={records.isPending && !!sheet.attendance_ids.length} error={records.error} />
    {!sheet.attendance_ids.length && <p>Aucun pointage enregistré sur cette période.</p>}
    {contributing.map(row => <p key={row.id}>#{row.id} · {row.day} · {displayTime(row.clock_in_at)} → {displayTime(row.clock_out_at)} · {row.status}</p>)}
    {manager && <>
      <label>Jour à examiner<input type="date" value={reviewDay} onChange={event => setReviewDay(event.target.value)} /></label>
      {reviewDay && <AdditionalHoursReview key={`${sheet.employee_id}-${reviewDay}`} employeeId={sheet.employee_id} day={reviewDay} />}
    </>}
  </div>;
}

export function Timesheets({ manager }: { manager: boolean }) {
  const [params, setParams] = useSearchParams();
  const period: Period = params.get('sheetPeriod') === 'day' || params.get('sheetPeriod') === 'month' ? params.get('sheetPeriod') as Period : 'week';
  const day = params.get('sheetDate') || todayISO();
  const employeeId = params.get('sheetEmployee') ? Number(params.get('sheetEmployee')) : null;
  const update = (key: string, value: string) => setParams(current => { const next = new URLSearchParams(current); if (value) next.set(key, value); else next.delete(key); return next; });
  const query = useQuery({
    queryKey: ['attendance-timesheets', period, day],
    queryFn: () => api<TimesheetsResponse>(periodPath('timesheets', period, day)),
  });
  const employees = query.data?.employees ?? [];
  const selected = employees.find(item => item.employee_id === employeeId) ?? (!manager ? employees[0] : undefined);
  return <Card title={manager ? 'Feuilles de temps' : 'Mes heures travaillées'}>
    <div className="attendance-controls">
      <label>Période<select value={period} onChange={event => update('sheetPeriod', event.target.value)}>
        <option value="day">Jour</option><option value="week">Semaine</option><option value="month">Mois</option>
      </select></label>
      <label>Date de référence<input type="date" value={day} onChange={event => update('sheetDate', event.target.value)} /></label>
      {manager && <label>Employé<select value={employeeId ?? ''} onChange={event => update('sheetEmployee', event.target.value)}>
        <option value="">Toute l'équipe</option>
        {employees.map(item => <option key={item.employee_id} value={item.employee_id}>{item.employee}</option>)}
      </select></label>}
    </div>
    <LoadState pending={query.isPending} error={query.error} />
    {query.data && <>
      <p className="note">Du {query.data.period_start} au {query.data.period_end} (fin exclue) · fuseau : {query.data.timezone}. Référence contractuelle historique indisponible ; les durées réelles et planifiées restent consultables. Un écart positif ne constitue pas automatiquement des heures supplémentaires.</p>
      {manager && <Link className="button" to={`/chat?prompt=${encodeURIComponent(`Résume les feuilles de temps de la période ${period} contenant le ${day}${employeeId ? ` pour l'employé #${employeeId}` : ''}. Distingue heures planifiées, réelles et additionnelles approuvées, sans calculer de paie.`)}`}>
        Résumer les heures avec l’agent
      </Link>}
      <div className="table-scroll attendance-desktop-table"><table><caption>Comparaison des heures planifiées et travaillées</caption><thead><tr><th scope="col">Employé</th><th scope="col">Planifié</th><th scope="col">Réel</th><th scope="col">Écart +</th><th scope="col">Écart −</th><th scope="col">Approuvé</th><th scope="col">À revoir</th><th scope="col">Détail</th></tr></thead><tbody>
        {employees.filter(item => !employeeId || item.employee_id === employeeId).map(item => <tr key={item.employee_id}>
          <td>{item.employee}</td><td>{formatSeconds(item.planned_seconds)}</td><td>{formatSeconds(item.actual_seconds)}</td>
          <td>{formatSeconds(item.positive_difference_seconds)}</td><td>{formatSeconds(item.negative_difference_seconds)}</td>
          <td>{formatSeconds(item.approved_additional_seconds)}</td><td>{item.pending_count + item.incomplete_count + item.open_count + item.missing_shift_count}</td>
          <td><button type="button" onClick={() => update('sheetEmployee', String(item.employee_id))}>Voir</button></td>
        </tr>)}
      </tbody></table></div>
      <div className="attendance-mobile-list">{employees.filter(item => !employeeId || item.employee_id === employeeId).map(item => <article className="list-item" key={item.employee_id}>
        <h3>{item.employee}</h3><p>Réel : {formatSeconds(item.actual_seconds)} · Planifié : {formatSeconds(item.planned_seconds)}</p>
        <p>Écart positif : {formatSeconds(item.positive_difference_seconds)} · À revoir : {item.pending_count + item.incomplete_count + item.open_count + item.missing_shift_count}</p>
        <button type="button" onClick={() => update('sheetEmployee', String(item.employee_id))}>Voir le détail</button>
      </article>)}</div>
      {!employees.length && <p>Aucun employé sur la période.</p>}
      {selected && <SheetDetails key={`${selected.employee_id}-${period}-${day}`} sheet={selected} manager={manager} initialDay={day} />}
    </>}
  </Card>;
}
