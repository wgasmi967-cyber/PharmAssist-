import { useQuery } from '@tanstack/react-query';
import { Link, useSearchParams } from 'react-router-dom';
import { Cell, Legend, Pie, PieChart, ResponsiveContainer, Tooltip } from 'recharts';
import { api } from '../../services/api';
import type { Employee, Absence } from '../../types/domain';
import { Card, LoadState } from '../../components/ui';

export function EmployeeList({ employees }: { employees: Employee[] }) {
  return <div className="employee-list">{employees.map(e => <article key={e.id} className="employee"><span className={`avatar ${e.qualifie ? '' : 'blue'}`}>{e.nom.split(' ').map(n => n[0]).slice(0, 2).join('')}</span><div><h3>{e.nom}</h3><p>{e.role}</p><small>{e.disponibilites.join(', ')}</small></div><div className="employee-balance"><strong>{e.jours_conge_restants} j</strong><small>{e.heures_semaine} h / sem.</small></div></article>)}</div>;
}
export function Team() {
  const [params] = useSearchParams();
  const team = useQuery({ queryKey: ['employees'], queryFn: () => api<Employee[]>('/employees') });
  const recent = useQuery({ queryKey: ['recent-absences'], queryFn: () => api<Absence[]>('/team/recent-absences') });
  if (!team.data) return <LoadState pending={team.isPending} error={team.error} />;
  const pde = team.data.filter(e => e.qualifie).length;
  const selected = team.data.find(e => String(e.id) === params.get('employe'));
  return <><h1>Équipe de la pharmacie</h1><p className="note">Soldes et absences de référence du prototype. Les soldes courants figurent dans le portail employé.</p><div className="grid-two"><Card>{selected && <Link to="/team">Voir toute l’équipe</Link>}<EmployeeList employees={selected ? [selected] : team.data} /></Card><Card title="Répartition des rôles"><div className="chart"><ResponsiveContainer width="100%" height="100%"><PieChart><Pie data={[{ name: 'Pharmaciens PDE', value: pde }, { name: 'Préparateurs', value: team.data.length - pde }]} dataKey="value" innerRadius={60} outerRadius={90}><Cell fill="#059669" /><Cell fill="#38bdf8" /></Pie><Tooltip /><Legend /></PieChart></ResponsiveContainer></div><h2>Absences récentes</h2><LoadState pending={recent.isPending} error={recent.error} />{recent.data?.map(a => <div className="list-item" key={a.employe + a.date}><strong>{a.employe}</strong><p>{a.date} · {a.type}</p><span className="badge">{a.statut}</span></div>)}</Card></div></>;
}
