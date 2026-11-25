import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { api } from '../../services/api';
import { Feedback } from '../../components/ui';
import type { Identity } from '../../types/domain';

const schema = z.object({ username: z.string().min(1, 'Identifiant requis'), password: z.string().min(1, 'Mot de passe requis') });
export function Login() {
  const cache = useQueryClient();
  const form = useForm<z.infer<typeof schema>>({ resolver: zodResolver(schema) });
  const login = useMutation({ mutationFn: (values: z.infer<typeof schema>) => api<Identity>('/auth/login', 'POST', values), onSuccess: user => { cache.setQueryData(['me'], user); } });
  return <main className="login"><section className="card"><div className="brand">✚ PharmAssist</div><p>Votre espace de gestion RH</p><h1>Connexion</h1>
    <form onSubmit={form.handleSubmit(values => login.mutate(values))}>
      <label>Identifiant<input autoComplete="username" {...form.register('username')} /></label>
      <label>Mot de passe<input type="password" autoComplete="current-password" {...form.register('password')} /></label>
      {Object.values(form.formState.errors).map((error, i) => <p role="alert" key={i}>{error.message}</p>)}
      <button className="primary" disabled={login.isPending}>Se connecter</button>
      <Feedback pending={login.isPending} error={login.error} />
    </form></section></main>;
}
