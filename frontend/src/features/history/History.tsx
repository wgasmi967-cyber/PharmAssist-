import { useQuery } from '@tanstack/react-query';
import { api } from '../../services/api';
import type { Action } from '../../types/domain';
import { Card, LoadState } from '../../components/ui';

export function History() {
  const query = useQuery({ queryKey: ['history'], queryFn: () => api<Action[]>('/history') });
  if (!query.data) return <LoadState pending={query.isPending} error={query.error} />;
  const counts = query.data.reduce<Record<string, number>>((acc, a) => { acc[a.action] = (acc[a.action] || 0) + 1; return acc; }, {});
  return <><h1>Historique des actions RH</h1><div className="grid-two"><Card>{!query.data.length && <p>Aucune action enregistrée.</p>}{[...query.data].reverse().map((a, i) => <article className="list-item" key={i}><h3>{a.action.replaceAll('_', ' ')}</h3><small>{a.timestamp}</small><dl>{Object.entries(a.details).filter(([key]) => key !== 'remplace').map(([key, value]) => <div key={key}><dt>{key.replaceAll('_', ' ')}</dt><dd>{typeof value === 'object' ? JSON.stringify(value) : String(value)}</dd></div>)}</dl></article>)}</Card><Card title="Résumé">{Object.entries(counts).sort((a, b) => b[1] - a[1]).map(([name, count]) => <p className="split" key={name}><span>{name.replaceAll('_', ' ')}</span><strong>{count}</strong></p>)}<h2>Exports PDF</h2><div className="actions"><a className="button" href="/api/reports/planning.pdf">Planning</a><a className="button" href="/api/reports/conformite.pdf">Conformité</a></div></Card></div></>;
}
