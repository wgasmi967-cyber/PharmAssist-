import { useEffect, useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { api } from '../../services/api';
import { useAction } from '../../hooks/useAction';
import type { ChatMessage, Identity, ToolAction } from '../../types/domain';
import { Feedback, LoadState } from '../../components/ui';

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

export function Chat({ user, embedded = false, contextualActions = [] }: { user: Identity; embedded?: boolean; contextualActions?: { label: string; message: string }[] }) {
  const cache = useQueryClient();
  const [message, setMessage] = useState('');
  const [confirmReset, setConfirmReset] = useState(false);
  const logRef = useRef<HTMLDivElement>(null);
  const status = useQuery({ queryKey: ['chat-status'], queryFn: () => api<{ configured: boolean; model: string }>('/chat/status') });
  const history = useQuery({ queryKey: ['chat-history'], queryFn: () => api<ChatMessage[]>('/chat/history') });
  const action = useAction();
  const send = useMutation({ mutationFn: (value: string) => api<{ response: string; actions: ToolAction[] }>('/chat', 'POST', { message: value }), onSuccess: () => { setMessage(''); return cache.invalidateQueries(); } });
  const busy = send.isPending || action.isPending;
  const unavailable = !status.data?.configured;

  useEffect(() => {
    if (logRef.current) logRef.current.scrollTop = logRef.current.scrollHeight;
  }, [history.data, send.isPending]);

  const submitMessage = () => {
    const value = message.trim();
    if (value && !busy && !unavailable) send.mutate(value);
  };

  const questions = user.role === 'manager' ? managerQuestions : employeeQuestions;

  return <section className={embedded ? 'embedded-chat' : 'chat-page'}>
    <header className="chat-heading">
      <div>
        {embedded ? <h2 className="section-title">Mon Assistant RH</h2> : <h1>{user.role === 'manager' ? 'Agent IA' : 'Mon assistant RH'}</h1>}
        <p className="chat-status">{status.data?.configured ? `Modèle : ${status.data.model}` : 'Agent inactif. Configuration du fournisseur nécessaire.'}</p>
      </div>
      <div className="chat-heading-actions">
        <button disabled={busy || !history.data?.length} onClick={() => { send.reset(); action.mutate({ path: '/chat/history', method: 'DELETE' }); }}>Effacer la conversation</button>
        {user.role === 'manager' && <details className="chat-admin">
          <summary>Administration</summary>
          <button disabled={busy} onClick={() => setConfirmReset(true)}>Réinitialiser les données</button>
        </details>}
      </div>
    </header>
    <LoadState pending={status.isPending} error={status.error} />
    {!!contextualActions.length && user.role === 'manager' && <div className="chat-suggestions dashboard-ai-actions" aria-label="Actions IA du tableau de bord">
      {contextualActions.map(item => <button key={item.label} disabled={busy || unavailable} onClick={() => send.mutate(item.message)}>{item.label}</button>)}
    </div>}
    <div className="chat-workspace">
      <LoadState pending={history.isPending} error={history.error} />
      <div ref={logRef} className="chat-log" role="log" aria-live="polite" aria-relevant="additions text">
        {history.data?.length === 0 && <div className="chat-welcome">
          <h2>Comment puis-je vous aider ?</h2>
          <p>Posez votre question ou choisissez un exemple pour commencer.</p>
          <div className="chat-suggestions">
            {questions.map(([title, question]) => <button key={title} disabled={busy || unavailable} onClick={() => send.mutate(question)}>{title}</button>)}
          </div>
        </div>}
        {history.data?.map((item, index) => <article key={`${index}-${item.role}`} className={`chat-message ${item.role}`}>
          {item.role === 'user'
            ? <p className="user-bubble">{item.content}</p>
            : <div className="assistant-markdown"><ReactMarkdown remarkPlugins={[remarkGfm]}>{item.content}</ReactMarkdown></div>}
        </article>)}
        {send.data?.actions.length ? <details className="chat-actions">
          <summary>Actions effectuées ({send.data.actions.length})</summary>
          {send.data.actions.map((result, index) => <p key={`${result.outil}-${index}`} className={result.resultat.succes === false || result.resultat.erreur ? 'error' : 'success'}>
            <strong>{result.outil.replaceAll('_', ' ')}</strong> : {result.resultat.message || result.resultat.erreur || 'Résultat consulté'}
          </p>)}
        </details> : null}
      </div>
      {confirmReset && <div className="chat-reset-confirm" role="alert">
        <p>Cette action remplace le planning, les absences, les soldes, les notifications et l’historique par les données initiales du prototype.</p>
        <div className="actions">
          <button disabled={busy} onClick={() => action.mutate({ path: '/reset' }, { onSuccess: () => setConfirmReset(false) })}>Confirmer la réinitialisation</button>
          <button disabled={busy} onClick={() => setConfirmReset(false)}>Annuler</button>
        </div>
      </div>}
      {send.isPending && <p className="chat-thinking" role="status">
        <span className="chat-thinking-pill" aria-hidden="true" />
        L’assistant prépare sa réponse…
      </p>}
      <Feedback error={send.error || action.error} pending={action.isPending} />
      <form className="chat-composer" onSubmit={event => { event.preventDefault(); submitMessage(); }}>
        <label className="visually-hidden" htmlFor="chat-message">Votre message</label>
        <textarea
          id="chat-message"
          rows={1}
          maxLength={8000}
          value={message}
          onChange={event => setMessage(event.target.value)}
          onKeyDown={event => {
            if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
              event.preventDefault();
              submitMessage();
            }
          }}
          placeholder="Écrivez votre message…"
          aria-describedby="chat-keyboard-hint"
          disabled={busy || unavailable}
        />
        <button className="primary chat-send" type="submit" disabled={busy || unavailable || !message.trim()} aria-label="Envoyer le message">
          <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M12 19V5m-6 6 6-6 6 6" /></svg>
        </button>
      </form>
      <small id="chat-keyboard-hint" className="chat-keyboard-hint">Entrée pour envoyer · Maj+Entrée pour une nouvelle ligne</small>
    </div>
  </section>;
}
