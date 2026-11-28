import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Card, Feedback, LoadState } from '../../components/ui';
import { useAction } from '../../hooks/useAction';
import { api } from '../../services/api';

type Assignment = { key: string; employee_id: number; employee: string };
type Options = { employee_id: number; assignments: Assignment[] };
const statusLabels = {
  pending_acceptance: 'En attente du collègue', pending_approval: 'En attente du manager',
  approved: 'Approuvé', rejected: 'Rejeté', declined: 'Refusé', cancelled: 'Annulé',
  expired: 'Expiré', invalidated: 'Invalidé',
};
const actionLabels = {
  accept: 'Accepter', decline: 'Refuser', cancel: 'Annuler', approve: 'Approuver', reject: 'Rejeter',
};
type Exchange = {
  id: number; requester: string; recipient: string; offered: string; requested: string;
  status: keyof typeof statusLabels; reason: string; decision_reason: string | null;
  created_at: string; expires_at: string; accepted_at: string | null; reviewed_at: string | null;
  validation: string | null;
  actions: (keyof typeof actionLabels)[];
};

function slotLabel(key: string) {
  const [day, shift] = key.split('/');
  return `${day} · ${shift === 'matin' ? 'Matin' : 'Après-midi'}`;
}

function RequestForm({ options }: { options: Options }) {
  const send = useAction();
  const [offered, setOffered] = useState('');
  const [choice, setChoice] = useState('');
  const [reason, setReason] = useState('');
  const mine = options.assignments.filter(item => item.employee_id === options.employee_id);
  const others = options.assignments.filter(item => item.employee_id !== options.employee_id && item.key !== offered);
  const chosen = others.find(item => `${item.employee_id}/${item.key}` === choice);
  const available = mine.some(item => item.key === offered);
  if (!mine.length) return <p>Aucun créneau futur disponible pour un échange cette semaine.</p>;
  return <form onSubmit={event => {
    event.preventDefault();
    if (available && chosen) send.mutate({
      path: '/exchanges', body: { offered, requested: chosen.key, recipient_id: chosen.employee_id, reason },
    }, { onSuccess: () => { setOffered(''); setChoice(''); setReason(''); } });
  }}>
    <label>Mon créneau<select required value={available ? offered : ''} onChange={event => { setOffered(event.target.value); setChoice(''); }}>
      <option value="">Choisir un créneau</option>
      {mine.map(item => <option key={item.key} value={item.key}>{slotLabel(item.key)}</option>)}
    </select></label>
    <label>Créneau du collègue<select required disabled={!available} value={chosen ? choice : ''} onChange={event => setChoice(event.target.value)}>
      <option value="">Choisir un collègue et son créneau</option>
      {others.map(item => {
        const value = `${item.employee_id}/${item.key}`;
        return <option key={value} value={value}>{item.employee} · {slotLabel(item.key)}</option>;
      })}
    </select></label>
    <label>Motif (facultatif)<input value={reason} maxLength={1000} onChange={event => setReason(event.target.value)} /></label>
    <button className="primary" disabled={!available || !chosen || send.isPending}>Demander l’échange</button>
    <Feedback error={send.error} pending={send.isPending} />
  </form>;
}

function ExchangeItem({ exchange, refresh }: { exchange: Exchange; refresh: () => void }) {
  const action = useAction();
  const [reason, setReason] = useState('');
  return <article className="list-item">
    <h3>Échange n°{exchange.id} · {statusLabels[exchange.status]}</h3>
    <p>{exchange.requester} · {slotLabel(exchange.offered)} ↔ {exchange.recipient} · {slotLabel(exchange.requested)}</p>
    {exchange.reason && <p>Motif de la demande : {exchange.reason}</p>}
    {exchange.decision_reason && <p>Motif de la décision : {exchange.decision_reason}</p>}
    {exchange.validation && <p>{exchange.validation}</p>}
    <small>Créé le {new Date(exchange.created_at).toLocaleString('fr-FR')}{exchange.accepted_at
      && ` · Accepté le ${new Date(exchange.accepted_at).toLocaleString('fr-FR')}`}</small>
    <small>{exchange.reviewed_at ? `Décision le ${new Date(exchange.reviewed_at).toLocaleString('fr-FR')}`
      : `Expire le ${new Date(exchange.expires_at).toLocaleString('fr-FR')}`}</small>
    {!!exchange.actions.length && <>
      {exchange.actions.some(key => key !== 'approve' && key !== 'accept') && <label>Motif de la décision (facultatif)
        <input value={reason} maxLength={1000} onChange={event => setReason(event.target.value)} />
      </label>}
      <div className="actions">{exchange.actions.map(key => <button key={key} type="button" disabled={action.isPending}
        onClick={() => action.mutate({ path: `/exchanges/${exchange.id}/${key}`, body: { reason } }, { onError: refresh })}>
        {actionLabels[key]}
      </button>)}</div>
    </>}
    <Feedback error={action.error} pending={action.isPending} />
  </article>;
}

export function Exchanges({ manager }: { manager: boolean }) {
  const list = useQuery({ queryKey: ['exchanges'], queryFn: () => api<{ exchanges: Exchange[] }>('/exchanges') });
  const options = useQuery({ queryKey: ['exchange-options'], queryFn: () => api<Options>('/exchanges/options'), enabled: !manager });
  const pending = list.data?.exchanges.filter(item => item.status === 'pending_approval').length;
  return <>
    <h1>Échanges de créneaux</h1>
    {!manager && <Card title="Nouvelle demande">
      <LoadState pending={options.isPending} error={options.error} />
      {options.data && <RequestForm options={options.data} />}
    </Card>}
    <Card title="Suivi et historique">
      <LoadState pending={list.isPending} error={list.error} />
      {manager && pending !== undefined && <p role="status">{pending} échange(s) à examiner</p>}
      {list.data?.exchanges.length === 0 && <p>Aucun échange enregistré.</p>}
      {list.data?.exchanges.map(item => <ExchangeItem key={item.id} exchange={item} refresh={() => { void list.refetch(); }} />)}
    </Card>
  </>;
}
