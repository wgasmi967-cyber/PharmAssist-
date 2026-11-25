import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Navigate, NavLink, Route, Routes } from 'react-router-dom';
import { api, ApiError } from '../services/api';
import type { Identity } from '../types/domain';
import { Feedback, LoadState } from '../components/ui';
import { Login } from '../features/auth/Login';
import { Dashboard } from '../features/dashboard/Dashboard';
import { Planning } from '../features/planning/Planning';
import { Team } from '../features/employees/Team';
import { Leave } from '../features/leave/Leave';
import { Alerts } from '../features/alerts/Alerts';
import { Compliance } from '../features/compliance/Compliance';
import { History } from '../features/history/History';
import { Portal } from '../features/portal/Portal';
import { Chat } from '../features/chat/Chat';

const managerLinks = [['/', 'Tableau de bord'], ['/chat', 'Agent IA'], ['/planning', 'Planning'], ['/team', 'Équipe'], ['/alerts', 'Alertes'], ['/compliance', 'Conformité'], ['/history', 'Historique'], ['/employees', 'Employés']];
const employeeLinks = [['/portal', 'Mon espace'], ['/chat', 'Mon assistant RH']];

export function App() {
  const cache = useQueryClient();
  const [theme, setTheme] = useState(() => localStorage.getItem('pharmassist-theme') || 'dark');
  const session = useQuery({ queryKey: ['me'], retry: false, queryFn: async () => {
    try { return await api<Identity>('/auth/me'); }
    catch (error) { if (error instanceof ApiError && error.status === 401) return null; throw error; }
  } });
  const logout = useMutation({ mutationFn: () => api('/auth/logout', 'POST'), onSuccess: () => {
    cache.removeQueries({ predicate: q => q.queryKey[0] !== 'me' });
    cache.setQueryData(['me'], null);
  } });
  useEffect(() => { document.documentElement.dataset.theme = theme; localStorage.setItem('pharmassist-theme', theme); }, [theme]);
  useEffect(() => {
    const expire = () => {
      cache.removeQueries({ predicate: q => q.queryKey[0] !== 'me' });
      cache.setQueryData(['me'], null);
    };
    window.addEventListener('pharmassist-session-expired', expire);
    return () => window.removeEventListener('pharmassist-session-expired', expire);
  }, [cache]);
  if (session.isPending) return <main className="login"><LoadState pending error={null} /></main>;
  if (session.error) return <main className="login"><Feedback error={session.error} /><button onClick={() => session.refetch()}>Réessayer</button></main>;
  if (!session.data) return <Login />;
  const user = session.data, manager = user.role === 'manager';
  return <div className="shell" key={user.username}><a className="skip-link" href="#main">Aller au contenu</a><aside className="sidebar"><div className="brand"><span aria-hidden="true">✚</span> PharmAssist</div><p className="brand-subtitle">Gestion RH · Pharmacie</p><nav aria-label="Navigation principale">{(manager ? managerLinks : employeeLinks).map(([path, label]) => <NavLink end to={path} key={path}>{label}</NavLink>)}</nav><div className="account"><strong>{user.employee || user.username}</strong><small>{manager ? 'Manager' : 'Employé'}</small><button onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}>Mode {theme === 'dark' ? 'clair' : 'sombre'}</button><button disabled={logout.isPending} onClick={() => logout.mutate()}>Se déconnecter</button><Feedback error={logout.error} /></div></aside><main id="main" className="main"><Routes>{manager ? <><Route path="/" element={<Dashboard />} /><Route path="/planning" element={<Planning />} /><Route path="/team" element={<Team />} /><Route path="/employees" element={<Leave />} /><Route path="/alerts" element={<Alerts />} /><Route path="/compliance" element={<Compliance />} /><Route path="/history" element={<History />} /></> : <Route path="/portal" element={<Portal />} />}<Route path="/chat" element={<Chat user={user} />} /><Route path="*" element={<Navigate replace to={manager ? '/' : '/portal'} />} /></Routes></main></div>;
}
