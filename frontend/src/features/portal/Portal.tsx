import { useQuery } from '@tanstack/react-query';
import { api } from '../../services/api';
import { useAction } from '../../hooks/useAction';
import type { Portal as PortalData, Notification } from '../../types/domain';
import { Card, Feedback, LoadState } from '../../components/ui';
import { AbsenceList, LeaveForm } from '../leave/Leave';
import { Chat } from '../chat/Chat';
import type { Identity } from '../../types/domain';

export function Portal({ user }: { user: Identity }) {
  const portal = useQuery({ queryKey: ['portal'], queryFn: () => api<PortalData>('/portal') });
  const notices = useQuery({ queryKey: ['notifications'], queryFn: () => api<{ notifications: Notification[]; non_lues: number }>('/notifications') });
  const action = useAction();
  if (!portal.data) return <LoadState pending={portal.isPending} error={portal.error} />;
  const d = portal.data;
  return <>
    <header className="portal-profile">
      <span className="avatar">{d.employe.split(' ').map(part => part[0]).slice(0, 2).join('')}</span>
      <div><h1>Mon espace</h1><p>{d.employe} · {d.role}</p></div>
      <strong className="portal-balance">{d.solde_conges}<small>jours congés restants</small></strong>
    </header>
    <div className="portal-grid">
      <Chat user={user} embedded />
      <div className="portal-details">
        <Card title="Mes notifications">
          <LoadState pending={notices.isPending} error={notices.error} />
          {notices.data?.notifications.length === 0 && <p>Aucune notification.</p>}
          {notices.data?.notifications.slice(-8).reverse().map(n => <article className={`notice ${n.lu ? 'read' : ''}`} key={n.id}><strong>{n.type}</strong><p>{n.message}</p><small>{n.timestamp} · {n.lu ? 'Lue' : 'Non lue'}</small></article>)}
          {!!notices.data?.non_lues && <button disabled={action.isPending} onClick={() => action.mutate({ path: '/notifications/read' })}>Marquer tout comme lu</button>}
          <Feedback error={action.error} pending={action.isPending} />
        </Card>
        <Card title="Mes shifts">
          {d.shifts_semaine.length ? d.shifts_semaine.map(s => <p className="split" key={s.jour}><strong>{s.jour}</strong><span className="badge">{s.shift}</span></p>) : <p>Aucun shift planifié.</p>}
        </Card>
        <Card title="Nouvelle demande d’absence"><LeaveForm employee={d.employe} /></Card>
        <Card title="Mes absences"><AbsenceList absences={d.mes_absences} /></Card>
      </div>
    </div>
  </>;
}
