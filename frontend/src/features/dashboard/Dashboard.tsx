import { useQuery } from '@tanstack/react-query';
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { api } from '../../services/api';
import type { Dashboard as DashboardData } from '../../types/domain';
import { Card, LoadState, Metric } from '../../components/ui';

export function Dashboard() {
  const query = useQuery({ queryKey: ['dashboard'], queryFn: () => api<DashboardData>('/dashboard') });
  if (!query.data) return <LoadState pending={query.isPending} error={query.error} />;
  const d = query.data;
  return <><header className="page-heading"><p className="eyebrow">Gestion des ressources humaines</p><h1>Tableau de bord</h1><p>{d.pharmacy.nom} · {d.pharmacy.ville}</p><small>{d.pharmacy.horaires}</small></header>
    <div className="metrics"><Metric label="Taux de couverture" value={`${d.metrics.taux_couverture}%`} /><Metric label="Employés actifs" value={d.employees} /><Metric label="Pharmaciens PDE" value={d.pde} /><Metric label="Absences ce mois" value={d.metrics.absences_ce_mois} /><Metric label="Alertes actives" value={d.metrics.alertes_actives} /><Metric label="Score conformité" value={`${d.compliance_score}%`} /></div>
    <p className="note">Indicateurs et contrôles du jeu de référence du prototype.</p>
    <div className="grid-two"><Card title="Effectif par jour"><div className="chart"><ResponsiveContainer width="100%" height="100%"><BarChart data={d.staffing}><CartesianGrid strokeDasharray="3 3" vertical={false} /><XAxis dataKey="jour" /><YAxis allowDecimals={false} /><Tooltip /><Legend /><Bar dataKey="matin" name="Matin" fill="#059669" radius={[4, 4, 0, 0]} /><Bar dataKey="apres_midi" name="Après-midi" fill="#38bdf8" radius={[4, 4, 0, 0]} /></BarChart></ResponsiveContainer></div></Card>
    <Card title="Heures planifiées"><div className="hours">{d.metrics.heures_planifiees_semaine}<span> / {d.metrics.heures_legales_semaine} h</span></div><progress max={d.metrics.heures_legales_semaine} value={d.metrics.heures_planifiees_semaine} /><p>Heures planifiées et légales de référence.</p></Card></div>
  </>;
}
