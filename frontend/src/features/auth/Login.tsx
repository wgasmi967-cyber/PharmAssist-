import { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useForm } from 'react-hook-form';
import { useLocation } from 'react-router-dom';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { api } from '../../services/api';
import { Feedback } from '../../components/ui';
import type { Identity } from '../../types/domain';
import { Brand } from '../../app/Navigation';
import { pharmacyPhotos } from '../../app/pharmacyPhotos';

const schema = z.object({ username: z.string().min(1, 'Identifiant requis'), password: z.string().min(1, 'Mot de passe requis') });
export function Login() {
  const cache = useQueryClient();
  const [showPassword, setShowPassword] = useState(false);
  const { state } = useLocation();
  const form = useForm<z.infer<typeof schema>>({ resolver: zodResolver(schema) });
  const login = useMutation({ gcTime: 0, mutationFn: (values: z.infer<typeof schema>) => api<Identity>('/auth/login', 'POST', values), onSuccess: user => { cache.setQueryData(['me'], user); } });
  return <main className="login"><section className={pharmacyPhotos.login ? 'card login-with-photo' : 'card'}>
    {pharmacyPhotos.login && <img className="login-pharmacy-photo" src={pharmacyPhotos.login} alt="" />}
    <div className="login-fields"><Brand /><p>Votre espace de gestion RH</p><h1>Connexion</h1>
    <form onSubmit={form.handleSubmit(values => login.mutate(values))}>
      {state?.notice && <Feedback message={state.notice} />}
      <label>Identifiant ou email<input autoComplete="username" maxLength={320} aria-invalid={!!form.formState.errors.username} {...form.register('username')} /></label>
      {form.formState.errors.username && <p className="error" role="alert">{form.formState.errors.username.message}</p>}
      <label>Mot de passe<input type={showPassword ? 'text' : 'password'} autoComplete="current-password" maxLength={256} aria-invalid={!!form.formState.errors.password} {...form.register('password')} /></label>
      {form.formState.errors.password && <p className="error" role="alert">{form.formState.errors.password.message}</p>}
      <button type="button" className="auth-inline-control" onClick={() => setShowPassword(value => !value)}>{showPassword ? 'Masquer' : 'Afficher'} le mot de passe</button>
      <button className="primary" disabled={login.isPending}>Se connecter</button>
      <Feedback pending={login.isPending} error={login.error} />
    </form>
    <p className="auth-help">Vous n’avez pas de compte ou avez oublié votre mot de passe ? Contactez votre manager.</p>
    </div>
  </section></main>;
}
