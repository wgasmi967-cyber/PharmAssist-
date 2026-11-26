import { useQuery } from '@tanstack/react-query';
import { api } from '../../services/api';
import type { Employee, Planning as PlanningData } from '../../types/domain';
import { Card, LoadState } from '../../components/ui';
import { HoursGauge, StaffingChart } from '../dashboard/Dashboard';

const days = ['lundi', 'mardi', 'mercredi', 'jeudi', 'vendredi', 'samedi'];
export function PlanningTable({ planning, employees }: { planning: PlanningData; employees: Employee[] }) {
  return <div className="table-scroll"><table><thead><tr><th>Employé</th>{days.map(d => <th key={d}>{d}</th>)}</tr></thead><tbody>{employees.map(e => <tr key={e.id}><th>{e.nom}<small>{e.qualifie ? 'Pharmacien PDE' : 'Préparateur'}</small></th>{days.map(day => {
    const m = planning[day]?.matin.includes(e.nom), a = planning[day]?.apres_midi.includes(e.nom);
    return <td key={day}><span className={m || a ? 'badge' : 'muted'}>{m && a ? 'Journée' : m ? 'Matin' : a ? 'Après-midi' : '—'}</span></td>;
  })}</tr>)}</tbody></table></div>;
}
export function Planning() {
  const plan = useQuery({ queryKey: ['planning'], queryFn: () => api<{ planning: PlanningData }>('/planning') });
  const team = useQuery({ queryKey: ['employees'], queryFn: () => api<Employee[]>('/employees') });
  const overview = useQuery({ queryKey: ['dashboard'], queryFn: () => api<{ staffing: { jour: string; matin: number; apres_midi: number }[]; metrics: Record<string, number> }>('/dashboard') });
  if (!plan.data || !team.data || !overview.data) return <LoadState pending={plan.isPending || team.isPending || overview.isPending} error={plan.error || team.error || overview.error} />;
  return <>
    <h2 className="section-title">Planning de la semaine</h2>
    <Card><PlanningTable planning={plan.data.planning} employees={team.data} />
      <p>Les modifications et la génération se font dans l’Agent IA.</p>
      <a className="button" href="/api/reports/planning.pdf">Exporter le planning PDF</a>
    </Card>
    <div className="grid-two">
      <Card title="Effectif par jour"><StaffingChart staffing={overview.data.staffing} /></Card>
      <Card title="Heures planifiées vs légales">
        <HoursGauge planned={overview.data.metrics.heures_planifiees_semaine} legal={overview.data.metrics.heures_legales_semaine} />
      </Card>
    </div>
  </>;
}
