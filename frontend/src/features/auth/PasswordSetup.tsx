import { useState, type FormEvent } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useNavigate } from 'react-router-dom';
import { Card, Feedback } from '../../components/ui';
import { api } from '../../services/api';

export function PasswordSetup({ required = false }: { required?: boolean }) {
  const navigate = useNavigate();
  const cache = useQueryClient();
  const [show, setShow] = useState(false);
  const [error, setError] = useState('');
  const save = useMutation({
    gcTime: 0,
    mutationFn: (fields: { password: string; current_password: string }) => api('/auth/password', 'POST', fields),
    onSuccess: () => {
      cache.removeQueries({ predicate: query => query.queryKey[0] !== 'me' });
      cache.setQueryData(['me'], null);
      navigate('/sign-in', { replace: true, state: { notice: 'Mot de passe enregistré. Vous pouvez vous connecter.' } });
    },
  });
  const logout = useMutation({ mutationFn: () => api('/auth/logout', 'POST'), onSuccess: () => {
    cache.setQueryData(['me'], null);
    navigate('/sign-in', { replace: true });
  } });

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const password = String(form.get('password'));
    if (password !== form.get('confirmation')) {
      setError('Les mots de passe ne correspondent pas.');
      return;
    }
    setError('');
    save.mutate({ password, current_password: String(form.get('current_password')) });
  }

  return <Card>
    <h1>{required ? 'Choisir votre mot de passe' : 'Modifier mon mot de passe'}</h1>
    {required && <p>Votre mot de passe temporaire doit être remplacé avant d’accéder à PharmAssist.</p>}
    <form className="auth-password-form" onSubmit={submit}>
      <label>Mot de passe actuel<input name="current_password" type={show ? 'text' : 'password'} autoComplete="current-password" required maxLength={256} /></label>
      <label>Nouveau mot de passe<input name="password" type={show ? 'text' : 'password'} autoComplete="new-password" required minLength={12} maxLength={256} aria-describedby="password-length" /></label>
      <small id="password-length">12 caractères minimum.</small>
      <label>Confirmer le mot de passe<input name="confirmation" type={show ? 'text' : 'password'} autoComplete="new-password" required minLength={12} maxLength={256} /></label>
      {error && <p className="error" role="alert">{error}</p>}
      <button type="button" className="auth-inline-control" onClick={() => setShow(value => !value)}>{show ? 'Masquer' : 'Afficher'} les mots de passe</button>
      <button type="submit" className="primary" disabled={save.isPending}>Enregistrer le mot de passe</button>
      <Feedback pending={save.isPending} error={save.error} />
    </form>
    {required && <><button type="button" onClick={() => logout.mutate()} disabled={logout.isPending}>Se déconnecter</button>
      <Feedback error={logout.error} /></>}
  </Card>;
}
