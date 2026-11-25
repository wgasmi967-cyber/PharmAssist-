import { useQuery } from '@tanstack/react-query';
import { Bar, BarChart, Cell, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { api } from '../../services/api';
import { Card, LoadState } from '../../components/ui';

type AlertData = { alerts: { type: string; message: string; niveau: string; semaine: string }[]; forecast: { mois: string; charge: number }[] };
export function Alerts() {
  const query = useQuery({ queryKey: ['alerts'], queryFn: () => api<AlertData>('/alerts') });
  if (!query.data) return <LoadState pending={query.isPending} error={query.error} />;
  return <><h1>Alertes et anticipation</h1><p className="note">Alertes et prévision de référence du prototype.</p><div className="grid-two"><Card title="Alertes actives">{query.data.alerts.length ? query.data.alerts.map((a, i) => <article className={`notice ${a.niveau}`} key={i}><h3>{a.type}</h3><small>{a.semaine}</small><p>{a.message}</p></article>) : <p>Aucune alerte.</p>}</Card><Card title="Prévision d’activité"><div className="chart"><ResponsiveContainer width="100%" height="100%"><BarChart data={query.data.forecast}><XAxis dataKey="mois" /><YAxis domain={[0, 100]} /><Tooltip /><ReferenceLine y={85} stroke="#dc2626" strokeDasharray="4 4" /><Bar dataKey="charge" name="Indice de charge">{query.data.forecast.map(a => <Cell key={a.mois} fill={a.charge >= 85 ? '#dc2626' : a.charge >= 75 ? '#b45309' : '#059669'} />)}</Bar></BarChart></ResponsiveContainer></div><p>Critique ≥ 85 · Élevée ≥ 75 · Normale &lt; 75</p><details><summary>Valeurs mensuelles</summary><ul>{query.data.forecast.map(a => <li key={a.mois}>{a.mois} : {a.charge}</li>)}</ul></details></Card></div></>;
}
