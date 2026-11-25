import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../services/api';
import { useAction } from '../../hooks/useAction';
import type { ChatMessage, Identity, ToolAction } from '../../types/domain';
import { Card, Feedback, LoadState } from '../../components/ui';

const managerQuestions = [
  ['Remplacement urgent', 'Marie est absente demain matin, qui peut la remplacer ?'],
  ['Générer planning', "Génère le planning de la semaine prochaine pour toute l'équipe"],
  ['Périodes de surcharge', 'Quelles sont les semaines à risque de surcharge ce mois-ci ?'],
  ['Congés Karim', 'Karim demande un congé payé du 15 au 19 mars, est-ce possible ?'],
  ['Règles légales', 'Quelles sont les règles légales sur les heures de travail en pharmacie ?'],
  ['Bilan RH', 'Donne-moi un bilan RH de la semaine en cours'],
  ['Conformité', 'Quelles violations de conformité sont actives en ce moment ?'],
  ['Créer absence', "Crée une demande d'absence pour Karim Benali le 2025-03-15 de type Congé payé"],
  ['Planning simulé', "Génère une proposition de planning pour la semaine, sans remplacer l'actuel"],
];
const employeeQuestions = [
  ['Mes shifts', 'Quels sont mes shifts cette semaine ?'], ['Mes absences', "Montre-moi mes demandes d'absence en cours"],
  ['Poser un congé', 'Je voudrais poser un congé payé le 2025-03-20'], ['Notifications', "Est-ce que j'ai des notifications ?"],
  ['Mes droits', 'Combien de jours de congés me restent-il ?'],
];

export function Chat({ user }: { user: Identity }) {
  const cache = useQueryClient();
  const [message, setMessage] = useState('');
  const [confirmReset, setConfirmReset] = useState(false);
  const status = useQuery({ queryKey: ['chat-status'], queryFn: () => api<{ configured: boolean; model: string }>('/chat/status') });
  const history = useQuery({ queryKey: ['chat-history'], queryFn: () => api<ChatMessage[]>('/chat/history') });
  const action = useAction();
  const send = useMutation({ mutationFn: (value: string) => api<{ response: string; actions: ToolAction[] }>('/chat', 'POST', { message: value }), onSuccess: () => { setMessage(''); return cache.invalidateQueries(); } });
  const busy = send.isPending || action.isPending;
  const unavailable = !status.data?.configured;
  return <><h1>{user.role === 'manager' ? 'Agent IA' : 'Mon assistant RH'}</h1><p className="note">{status.data?.configured ? `Hugging Face · ${status.data.model}` : 'Agent inactif. Configuration du fournisseur nécessaire.'}</p><LoadState pending={status.isPending} error={status.error} /><div className="grid-two"><Card title="Conversation"><LoadState pending={history.isPending} error={history.error} /><div className="chat-log" role="log" aria-live="polite">{history.data?.length === 0 && <p>Posez une question ou utilisez les suggestions.</p>}{history.data?.map((m, i) => <article key={i} className={`message ${m.role}`}><strong>{m.role === 'user' ? user.employee || 'Manager' : 'PharmAssist'}</strong><p>{m.content}</p></article>)}</div>{send.data?.actions.map((a, i) => <p key={i} className={a.resultat.succes === false || a.resultat.erreur ? 'error' : 'success'}>{a.outil.replaceAll('_', ' ')} : {a.resultat.message || a.resultat.erreur || 'Résultat consulté'}</p>)}<form onSubmit={e => { e.preventDefault(); if (message.trim()) send.mutate(message); }}><label>Message<textarea maxLength={8000} value={message} onChange={e => setMessage(e.target.value)} placeholder="Votre demande…" /></label><button className="primary" disabled={busy || unavailable || !message.trim()}>Envoyer</button></form><Feedback error={send.error || action.error} pending={busy} /><button disabled={busy} onClick={() => { send.reset(); action.mutate({ path: '/chat/history', method: 'DELETE' }); }}>Effacer conversation</button></Card><Card title="Questions rapides"><div className="suggestions">{(user.role === 'manager' ? managerQuestions : employeeQuestions).map(([title, question]) => <button key={title} disabled={busy || unavailable} onClick={() => send.mutate(question)}>{title}</button>)}</div>{user.role === 'manager' && <div className="reset"><button disabled={busy} onClick={() => setConfirmReset(true)}>Réinitialiser les données</button>{confirmReset && <div role="alert"><p>Cette action remplace le planning, les absences, les soldes, les notifications et l’historique par les données initiales du prototype.</p><div className="actions"><button disabled={busy} onClick={() => action.mutate({ path: '/reset' }, { onSuccess: () => setConfirmReset(false) })}>Confirmer la réinitialisation</button><button onClick={() => setConfirmReset(false)}>Annuler</button></div></div>}</div>}</Card></div></>;
}
