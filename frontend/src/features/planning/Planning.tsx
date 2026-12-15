import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { api } from '../../services/api';
import type { Employee, Planning as PlanningData } from '../../types/domain';
import { Card, LoadState, PageHeader } from '../../components/ui';

const days = ['lundi', 'mardi', 'mercredi', 'jeudi', 'vendredi', 'samedi'];
type ShiftFocus = { jour: string; shift: string };
export function PlanningTable({ planning, employees, focus }: { planning: PlanningData; employees: Employee[]; focus?: ShiftFocus }) {
  return <div className="table-scroll"><table><thead><tr><th>Employé</th>{days.map(d => <th key={d}>{d}{focus?.jour === d && <small>{focus.shift === 'matin' ? 'Matin' : 'Après-midi'}</small>}</th>)}</tr></thead><tbody>{employees.map(e => <tr key={e.id}><th>{e.nom}<small>{e.qualifie ? 'Pharmacien PDE' : 'Préparateur'}</small></th>{days.map(day => {
    const m = planning[day]?.matin.includes(e.nom), a = planning[day]?.apres_midi.includes(e.nom);
    const selected = focus?.jour === day;
    const shiftLabel = focus?.shift === 'matin' ? 'Matin' : 'Après-midi';
    const assigned = selected ? focus.shift === 'matin' ? m : a : m || a;
    const label = selected ? assigned ? shiftLabel : 'Non planifié' : m && a ? 'Journée' : m ? 'Matin' : a ? 'Après-midi' : '—';
    return <td key={day} className={selected ? 'planning-focus' : undefined} aria-label={selected ? `${day} · ${shiftLabel} · ${e.nom} · ${assigned ? 'Planifié' : 'Non planifié'}` : undefined}><span className={assigned ? 'badge' : 'muted'}>{label}</span></td>;
  })}</tr>)}</tbody></table></div>;
}

const periods = [
  ['matin', 'Matin', 'Matin uniquement'],
  ['apres_midi', 'Après-midi', 'Après-midi uniquement'],
  ['journee', 'Journée', 'Les deux demi-journées'],
] as const;
const noPharmacist = '⚠️ AUCUN PDE DISPONIBLE';

export function ShiftPlanningTable({ planning, focus }: { planning: PlanningData; focus?: ShiftFocus }) {
  const rosters = days.map(day => {
    const morning = new Set(planning[day]?.matin);
    const afternoon = new Set(planning[day]?.apres_midi);
    return {
      morningWarning: morning.delete(noPharmacist),
      afternoonWarning: afternoon.delete(noPharmacist),
      matin: [...morning].filter(name => !afternoon.has(name)),
      apres_midi: [...afternoon].filter(name => !morning.has(name)),
      journee: [...morning].filter(name => afternoon.has(name)),
    };
  });

  return <div className="table-scroll" tabIndex={0} role="region" aria-label="Planning par créneau"><table>
    <thead><tr><th scope="col">Créneau</th>{days.map(day => <th scope="col" key={day}>{day}</th>)}</tr></thead>
    <tbody>{periods.map(([key, label, description]) => <tr key={key}>
      <th scope="row">{label}<small>{description}</small></th>
      {days.map((day, index) => {
        const selected = focus?.jour === day && (focus.shift === key || key === 'journee');
        const dayRoster = rosters[index];
        const roster = dayRoster[key];
        const warning = key === 'matin' ? dayRoster.morningWarning : key === 'apres_midi' && dayRoster.afternoonWarning;
        return <td key={day} className={selected ? 'planning-focus' : undefined}>
          {warning && <small className="shift-warning">Aucun PDE disponible</small>}
          {roster.length ? <ul className="shift-roster">{roster.map(name => <li key={name}>{name}</li>)}</ul> : !warning && '—'}
        </td>;
      })}
    </tr>)}</tbody>
  </table></div>;
}

export function Planning() {
  const [view, setView] = useState<'employee' | 'shift'>('employee');
  const [params] = useSearchParams();
  const day = params.get('jour'), shift = params.get('shift');
  const focus = day && days.includes(day) && (shift === 'matin' || shift === 'apres_midi') ? { jour: day, shift } : undefined;
  const plan = useQuery({ queryKey: ['planning'], queryFn: () => api<{ planning: PlanningData }>('/planning') });
  const team = useQuery({ queryKey: ['employees'], queryFn: () => api<Employee[]>('/employees') });
  if (!plan.data || (view === 'employee' && !team.data)) return <LoadState pending={plan.isPending || team.isPending} error={plan.error || team.error} />;
  return <>
    <PageHeader eyebrow="Organisation de l’équipe" title="Planning de la semaine"
      description="Consultez la répartition des équipes par jour ou par créneau." />
    <Card>{focus && <p className="notice">Créneau concerné : <strong>{focus.jour} · {focus.shift === 'matin' ? 'Matin' : 'Après-midi'}</strong> · <Link to="/planning">Voir tout le planning</Link></p>}
      <div className="planning-switch" role="group" aria-label="Vue du planning">
        <button type="button" aria-pressed={view === 'employee'} onClick={() => setView('employee')}>Par employé</button>
        <button type="button" aria-pressed={view === 'shift'} onClick={() => setView('shift')}>Par créneau</button>
      </div>
      {view === 'employee' && team.data
        ? <PlanningTable planning={plan.data.planning} employees={team.data} focus={focus} />
        : <ShiftPlanningTable planning={plan.data.planning} focus={focus} />}
      <p>Les modifications et la génération se font dans l’Agent IA.</p>
      <a className="button" href="/api/reports/planning.pdf">Exporter le planning PDF</a>
    </Card>
  </>;
}
