import { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Navigate, NavLink, Route, Routes } from 'react-router-dom';
import { api, ApiError } from '../services/api';
import type { Identity } from '../types/domain';
import { Feedback, LoadState, Metric } from '../components/ui';
import { Login } from '../features/auth/Login';
import { Accounts } from '../features/auth/Accounts';
import { PasswordSetup } from '../features/auth/PasswordSetup';
import { Dashboard } from '../features/dashboard/Dashboard';
import { Planning } from '../features/planning/Planning';
import { Team } from '../features/employees/Team';
import { Leave } from '../features/leave/Leave';
import { Alerts } from '../features/alerts/Alerts';
import { Compliance } from '../features/compliance/Compliance';
import { History } from '../features/history/History';
import { Portal } from '../features/portal/Portal';
import { Chat } from '../features/chat/Chat';
import { Exchanges } from '../features/exchanges/Exchanges';
import { Attendance } from '../features/attendance/Attendance';
import type { Dashboard as DashboardData } from '../types/domain';

const managerLinks = [
  ['/', 'Tableau de bord'], ['/chat', 'Agent IA'], ['/planning', 'Planning'],
  ['/team', 'Équipe'], ['/alerts', 'Alertes'], ['/compliance', 'Conformité'],
  ['/history', 'Historique'], ['/employees', 'Employés'], ['/accounts', 'Comptes'], ['/exchanges', 'Échanges'], ['/attendance', 'Présences'],
];
const employeeLinks = [['/portal', 'Mon espace'], ['/chat', 'Mon assistant RH'], ['/exchanges', 'Échanges'], ['/attendance', 'Pointages']];

export function App() {
  const cache = useQueryClient();
  const [theme, setTheme] = useState(() => localStorage.getItem('pharmassist-theme') || 'dark');
  const session = useQuery({ queryKey: ['me'], retry: false, queryFn: async () => {
    try { return await api<Identity>('/auth/me'); }
    catch (error) { if (error instanceof ApiError && error.status === 401) return null; throw error; }
  } });
  const user = session.data;
  const manager = user?.role === 'manager';
  const exchanges = useQuery({
    queryKey: ['exchanges'],
    enabled: manager,
    queryFn: () => api<{ exchanges: { status: string }[] }>('/exchanges'),
    refetchInterval: 30000,
  });
  const pendingExchanges = exchanges.data?.exchanges?.filter(item => item.status === 'pending_approval').length ?? 0;
  const dashboard = useQuery({
    queryKey: ['dashboard'],
    enabled: manager,
    queryFn: () => api<DashboardData>('/dashboard'),
  });
  const agent = useQuery({
    queryKey: ['chat-status'],
    enabled: manager,
    queryFn: () => api<{ configured: boolean; model: string }>('/chat/status'),
  });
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
  if (!user) return <Login />;
  if (user.must_change_password) return <main className="login"><PasswordSetup required /></main>;
  const links = manager ? managerLinks : employeeLinks;
  const date = new Intl.DateTimeFormat('fr-FR', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' }).format(new Date());
  return <div className={`shell ${manager ? 'manager-shell' : 'employee-shell'}`} key={user.username}>
    <a className="skip-link" href="#main">Aller au contenu</a>
    <aside className="sidebar">
      <div className="brand-lockup">
        <div className="brand">PharmAssist</div>
        <p className="brand-subtitle">Agent RH intelligent</p>
      </div>
      {manager && dashboard.data && <section className="pharmacy-card" aria-label="Pharmacie">
        <span className="sidebar-label">Pharmacie</span>
        <strong>{dashboard.data.pharmacy.nom}</strong>
        <span>{dashboard.data.pharmacy.ville}</span>
        <span>{dashboard.data.pharmacy.horaires}</span>
      </section>}
      {manager && <section className={`agent-status ${agent.data?.configured ? 'is-on' : agent.data ? 'is-off' : ''}`} aria-live="polite">
        <strong>{agent.isPending ? 'Agent en vérification' : agent.data?.configured ? 'Agent actif' : agent.data ? 'Agent inactif' : 'État de l’agent indisponible'}</strong>
        <small>{agent.data?.model || (agent.isError ? 'Statut non disponible' : 'Connexion au fournisseur')}</small>
        <Feedback error={agent.error} />
      </section>}
      <div className="account">
        <strong>{user.employee || user.username}</strong>
        <small>{manager ? 'Manager' : 'Employé'}</small>
        <NavLink to="/account/password">Modifier mon mot de passe</NavLink>
        <button onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}>Mode {theme === 'dark' ? 'clair' : 'sombre'}</button>
        <button disabled={logout.isPending} onClick={() => logout.mutate()}>Se déconnecter</button>
        <Feedback error={logout.error} />
      </div>
      {manager && <footer className="sidebar-footer">Convention collective IDCC 1996<br />Pharmacie d’officine · France</footer>}
    </aside>
    <main id="main" className="main">
      {manager && <header className="app-header">
        <p className="eyebrow">Agent RH · IA générative · IDCC 1996</p>
        <h1>PharmAssist — Tableau de bord RH</h1>
        {dashboard.isPending ? <p>Chargement des informations de la pharmacie…</p> : dashboard.data
          ? <p>{dashboard.data.pharmacy.nom} · {dashboard.data.pharmacy.ville} · {date}</p>
          : <Feedback error={dashboard.error} />}
      </header>}
      {manager && dashboard.data && <section className="metrics" aria-label="Indicateurs RH">
        <Metric label="Taux de couverture" value={`${dashboard.data.metrics.taux_couverture}%`} tone="green" />
        <Metric label="Employés actifs" value={dashboard.data.employees} />
        <Metric label="Pharmaciens PDE" value={dashboard.data.pde} />
        <Metric label="Absences ce mois" value={dashboard.data.metrics.absences_ce_mois} tone="orange" />
        <Metric label="Alertes actives" value={dashboard.data.metrics.alertes_actives} tone="red" />
      </section>}
      <nav className="work-nav" aria-label="Navigation principale">
        {links.map(([path, label]) => <NavLink end={path === '/'} to={path} key={path}>{label}
          {manager && path === '/exchanges' && pendingExchanges > 0 && <span aria-live="polite"> · {pendingExchanges} à examiner</span>}
        </NavLink>)}
      </nav>
      <Routes>
        {manager ? <>
          <Route path="/" element={<Dashboard user={user} />} />
          <Route path="/planning" element={<Planning />} />
          <Route path="/team" element={<Team />} />
          <Route path="/employees" element={<Leave />} />
          <Route path="/accounts" element={<Accounts />} />
          <Route path="/alerts" element={<Alerts />} />
          <Route path="/compliance" element={<Compliance />} />
          <Route path="/history" element={<History />} />
        </> : <Route path="/portal" element={<Portal user={user} />} />}
        <Route path="/chat" element={<Chat user={user} />} />
        <Route path="/exchanges" element={<Exchanges manager={manager} />} />
        <Route path="/attendance" element={<Attendance manager={manager} />} />
        <Route path="/account/password" element={<PasswordSetup />} />
        <Route path="*" element={<Navigate replace to={manager ? '/' : '/portal'} />} />
      </Routes>
    </main>
  </div>;
}
