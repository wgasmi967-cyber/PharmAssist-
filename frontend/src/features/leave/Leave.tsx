import { useQuery } from '@tanstack/react-query';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { api } from '../../services/api';
import { useAction } from '../../hooks/useAction';
import type { Employee, Absence } from '../../types/domain';
import { Card, Feedback, LoadState } from '../../components/ui';
import { EmployeeList } from '../employees/Team';

const types = ['Maladie', 'Congé payé', 'Congé sans solde', 'Formation', 'Autre'] as const;
const schema = z.object({ employe: z.string().min(1, 'Employé requis'), date: z.string().regex(/^\d{4}-\d{2}-\d{2}$/, 'Date requise'), type_absence: z.enum(types) });
export function LeaveForm({ employees, employee }: { employees?: Employee[]; employee?: string }) {
  const action = useAction();
  const form = useForm<z.infer<typeof schema>>({ resolver: zodResolver(schema), defaultValues: { employe: employee || employees?.[0]?.nom || '', type_absence: 'Congé payé' } });
  return <form onSubmit={form.handleSubmit(body => action.mutate({ path: '/absences', body }))}>
    {employee ? <input type="hidden" {...form.register('employe')} /> : <label>Employé<select {...form.register('employe')}>{employees?.map(e => <option key={e.id}>{e.nom}</option>)}</select></label>}
    <label>Date<input type="date" {...form.register('date')} /></label><label>Type<select {...form.register('type_absence')}>{types.map(t => <option key={t}>{t}</option>)}</select></label>
    {Object.values(form.formState.errors).map((e, i) => <p role="alert" key={i}>{e.message}</p>)}
    <button className="primary" disabled={action.isPending}>Créer la demande</button><Feedback error={action.error} pending={action.isPending} message={action.data?.message} />
  </form>;
}
export function AbsenceList({ absences, manager = false }: { absences: Absence[]; manager?: boolean }) {
  const action = useAction();
  if (!absences.length) return <p>Aucune absence enregistrée.</p>;
  return <><Feedback error={action.error} pending={action.isPending} message={action.data?.message} />{absences.map(a => <article className="list-item" key={a.employe + a.date}><div><strong>{a.employe}</strong><p>{a.date} · {a.type}</p><span className="badge">{a.statut}</span>{a.remplacant && <p>Remplaçant : {a.remplacant}</p>}{a.motif_refus && <p>Motif : {a.motif_refus}</p>}</div>{manager && a.statut === 'En attente' && <div className="actions"><button disabled={action.isPending} onClick={() => action.mutate({ path: '/absences/approve', body: { employe: a.employe, date: a.date } })}>Approuver</button><button disabled={action.isPending} onClick={() => action.mutate({ path: '/absences/reject', body: { employe: a.employe, date: a.date } })}>Rejeter</button></div>}</article>)}</>;
}
export function Leave() {
  const team = useQuery({ queryKey: ['employees'], queryFn: () => api<Employee[]>('/employees') });
  const leave = useQuery({ queryKey: ['absences'], queryFn: () => api<{ absences: Absence[] }>('/absences') });
  if (!team.data || !leave.data) return <LoadState pending={team.isPending || leave.isPending} error={team.error || leave.error} />;
  return <><h1>Gestion des employés</h1><div className="grid-two"><Card title="Équipe actuelle"><EmployeeList employees={team.data} /><p className="note">Soldes de référence du prototype.</p></Card><Card title="Nouvelle demande d’absence"><LeaveForm employees={team.data} /></Card></div><Card title="Absences en attente"><AbsenceList manager absences={leave.data.absences.filter(a => a.statut === 'En attente')} /></Card></>;
}
