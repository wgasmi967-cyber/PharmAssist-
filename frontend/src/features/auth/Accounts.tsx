import { useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link, useSearchParams } from 'react-router-dom';
import { Card, Feedback, LoadState } from '../../components/ui';
import { api } from '../../services/api';

type Account = {
  employee_id: number;
  employee: string;
  username: string | null;
  email: string | null;
  status: 'missing' | 'pending' | 'active' | 'disabled';
  temporary_password_expires: string | null;
};
type Delivery = Account & { email_sent: boolean };
const statuses = { missing: 'Sans compte', pending: 'Mot de passe temporaire', active: 'Actif', disabled: 'Désactivé' };

function AccountRow({ account }: { account: Account }) {
  const cache = useQueryClient();
  const [confirmDisable, setConfirmDisable] = useState(false);
  const path = '/auth/accounts/' + account.employee_id;
  const refresh = () => cache.invalidateQueries({ queryKey: ['employee-accounts'] });
  const create = useMutation({
    mutationFn: (values: { username: string; email: string }) => api<Delivery>(path, 'POST', values),
    onSuccess: refresh,
  });
  const reset = useMutation({
    mutationFn: (email?: string) => api<Delivery>(path + '/reset', 'POST', { email: email || null }),
    onSuccess: refresh,
  });
  const state = useMutation({
    mutationFn: (enabled: boolean) => api(path, 'PATCH', { enabled }),
    onSuccess: () => { create.reset(); reset.reset(); setConfirmDisable(false); return refresh(); },
  });
  const busy = create.isPending || reset.isPending || state.isPending;
  const delivery = create.data || reset.data;
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const email = String(form.get('email') || '').trim();
    if (account.status === 'missing') create.mutate({ username: String(form.get('username') || '').trim(), email });
    else reset.mutate(email || undefined);
  }

  return <Card title={account.employee}>
    <p className="account-status">{statuses[account.status]}{account.username && <> · <strong>{account.username}</strong></>}</p>
    {account.email && <p className="account-status">{account.email}</p>}
    {account.status === 'missing' ? <form onSubmit={submit}>
      <label>Identifiant<input name="username" required maxLength={100} autoComplete="off" /></label>
      <label>Email professionnel<input name="email" type="email" required maxLength={320} autoComplete="off" /></label>
      <button type="submit" className="primary" disabled={busy}>Créer le compte et envoyer le mot de passe</button>
    </form> : account.status !== 'disabled' ? <form onSubmit={submit}>
      <label>{account.email ? 'Nouvel email (facultatif)' : 'Email professionnel'}
        <input name="email" type="email" required={!account.email} maxLength={320} autoComplete="off" />
      </label>
      <button type="submit" disabled={busy}>Générer et envoyer un nouveau mot de passe</button>
    </form> : null}
    <div className="actions">
      {account.status === 'disabled' ? <button disabled={busy} onClick={() => state.mutate(true)}>Réactiver l’accès</button>
        : account.status !== 'missing' && !confirmDisable && <button disabled={busy} onClick={() => setConfirmDisable(true)}>Désactiver l’accès</button>}
    </div>
    {confirmDisable && <div className="account-access-link">
      <p>Les sessions en cours seront révoquées.</p>
      <div className="actions">
        <button disabled={busy} onClick={() => state.mutate(false)}>Confirmer la désactivation</button>
        <button onClick={() => setConfirmDisable(false)}>Annuler</button>
      </div>
    </div>}
    {delivery && <Feedback message={delivery.email_sent
      ? 'Mot de passe temporaire envoyé à l’employé. Il expire dans 24 heures.'
      : 'Envoi de l’email échoué. Vérifiez SMTP puis générez un nouveau mot de passe.'} />}
    <Feedback pending={busy} error={create.error || reset.error || state.error} />
  </Card>;
}

export function Accounts() {
  const [params] = useSearchParams();
  const query = useQuery({ queryKey: ['employee-accounts'], queryFn: () => api<Account[]>('/auth/accounts') });
  const employeeId = params.get('employe');
  const accounts = query.data?.filter(account => !employeeId || String(account.employee_id) === employeeId);
  return <section className="employee-accounts">
    <h1>Comptes et accès</h1>
    {employeeId && <Link to="/employees/accounts">Voir tous les comptes</Link>}
    <p>Créez un compte pour un salarié de l’équipe. Son mot de passe temporaire est envoyé par email.</p>
    <LoadState pending={query.isPending} error={query.error} />
    {accounts?.length === 0 && <p>Aucun employé disponible.</p>}
    <div className="accounts-grid">{accounts?.map(account => <AccountRow key={account.employee_id} account={account} />)}</div>
  </section>;
}
