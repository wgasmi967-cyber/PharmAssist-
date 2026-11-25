import { useQuery } from '@tanstack/react-query';
import { Cell, Legend, Pie, PieChart, ResponsiveContainer, Tooltip } from 'recharts';
import { api } from '../../services/api';
import type { Compliance as Report } from '../../types/domain';
import { Card, LoadState, Metric } from '../../components/ui';

export function Compliance() {
  const query = useQuery({ queryKey: ['compliance'], queryFn: () => api<Report>('/compliance') });
  if (!query.data) return <LoadState pending={query.isPending} error={query.error} />;
  const report = query.data, r = report.rapport;
  const groups = Object.values(report.points_conformes.reduce<Record<string, { code: string; message: string; count: number }>>((result, v) => {
    result[v.code] ??= { code: v.code, message: v.message, count: 0 };
    result[v.code].count++;
    return result;
  }, {}));
  const chart = [{ name: 'Conformes', value: r.conformes }, { name: 'Critiques', value: r.violations_critiques }, { name: 'Mineures', value: r.violations_mineures }];
  return <><h1>Rapport de conformité</h1><p className="note">Contrôles du prototype sur données de référence. Ne constitue pas une validation juridique indépendante.</p><div className="metrics"><Metric label="Score" value={`${r.score_conformite}%`} /><Metric label="Vérifications" value={r.total_verifications} /><Metric label="Conformes" value={r.conformes} /><Metric label="Critiques" value={r.violations_critiques} /><Metric label="Mineures" value={r.violations_mineures} /></div><div className="grid-two"><Card title="Violations">{!report.violations_critiques.length && <p>Aucune violation critique détectée.</p>}{[...report.violations_critiques, ...report.violations_mineures].map((v, i) => <article className={`notice ${v.niveau}`} key={i}><h3>{v.code}</h3><p>{v.message}</p></article>)}</Card><Card title="Points conformes"><div className="chart"><ResponsiveContainer width="100%" height="100%"><PieChart><Pie data={chart} dataKey="value" innerRadius={55} outerRadius={85}><Cell fill="#059669" /><Cell fill="#dc2626" /><Cell fill="#b45309" /></Pie><Tooltip /><Legend /></PieChart></ResponsiveContainer></div>{groups.map(g => <article className="notice vert" key={g.code}><h3>{g.code} · {g.count}</h3><p>{g.message}</p></article>)}</Card></div><a className="button" href="/api/reports/conformite.pdf">Exporter le rapport PDF</a></>;
}
