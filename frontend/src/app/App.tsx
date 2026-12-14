import { useEffect, useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Navigate, NavLink, Route, Routes, useLocation } from 'react-router-dom';
import { api, ApiError } from '../services/api';
import type { Dashboard as DashboardData, Identity } from '../types/domain';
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
import { Documents } from '../features/documents/Documents';
import { Brand, Navigation, NavIcon } from './Navigation';
import { pharmacyPhotos } from './pharmacyPhotos';

export function App() {
  const cache = useQueryClient();
  const [theme, setTheme] = useState(() => localStorage.getItem('pharmassist-theme') || 'dark');
  const session = useQuery({ queryKey: ['me'], retry: false, queryFn: async () => {
    try { return await api<Identity>('/auth/me'); }
    catch (error) { if (error instanceof ApiError && error.status === 401) return null; throw error; }
  } });
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem('pharmassist-theme', theme);
  }, [theme]);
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
  if (session.data.must_change_password) return <main className="login"><PasswordSetup required /></main>;
  return <WorkArea key={session.data.username} user={session.data} theme={theme}
    toggleTheme={() => setTheme(theme === 'dark' ? 'light' : 'dark')} />;
}

function WorkArea({ user, theme, toggleTheme }: { user: Identity; theme: string; toggleTheme: () => void }) {
  const cache = useQueryClient();
  const location = useLocation();
  const manager = user.role === 'manager';
  const onDashboard = manager && location.pathname === '/';
  const home = manager ? '/' : '/portal';
  const [collapsed, setCollapsed] = useState(() => localStorage.getItem('pharmassist-sidebar') === 'collapsed');
  const [openGroup, setOpenGroup] = useState<string>();
  const drawer = useRef<HTMLDialogElement>(null);
  const profile = useRef<HTMLDetailsElement>(null);

  const exchanges = useQuery({
    queryKey: ['exchanges'],
    enabled: manager,
    queryFn: () => api<{ exchanges: { status: string }[] }>('/exchanges'),
    refetchInterval: 30000,
  });
  const pendingExchanges = exchanges.data?.exchanges?.filter(item => item.status === 'pending_approval').length ?? 0;
  const dashboard = useQuery({
    queryKey: ['dashboard'],
    enabled: onDashboard,
    queryFn: () => api<DashboardData>('/dashboard'),
  });
  const logout = useMutation({ mutationFn: () => api('/auth/logout', 'POST'), onSuccess: () => {
    cache.removeQueries({ predicate: q => q.queryKey[0] !== 'me' });
    cache.setQueryData(['me'], null);
  } });
  useEffect(() => {
    localStorage.setItem('pharmassist-sidebar', collapsed ? 'collapsed' : 'expanded');
  }, [collapsed]);
  const closeDrawer = () => drawer.current?.close();
  useEffect(() => {
    if (drawer.current?.open) drawer.current.close();
    if (profile.current) profile.current.open = false;
  }, [location.key]);
  useEffect(() => {
    const closeProfile = (event: PointerEvent) => {
      if (profile.current && event.target instanceof Node && !profile.current.contains(event.target)) {
        profile.current.open = false;
      }
    };
    const desktop = window.matchMedia?.('(min-width: 761px)');
    const onResize = () => { if (desktop?.matches) closeDrawer(); };
    document.addEventListener('pointerdown', closeProfile);
    desktop?.addEventListener('change', onResize);
    return () => {
      document.removeEventListener('pointerdown', closeProfile);
      desktop?.removeEventListener('change', onResize);
    };
  }, []);

  const navProps = { manager, pendingExchanges };
  const name = user.employee || user.username;
  const initials = name.split(/[\s@._-]+/).filter(Boolean).slice(0, 2).map(part => part[0]).join('').toLocaleUpperCase();
  const controls = <div className="workspace-controls">
    <button className="workspace-menu icon-control" type="button" aria-label="Ouvrir la navigation"
      aria-haspopup="dialog" onClick={() => drawer.current?.showModal()}><NavIcon name="menu" /></button>
    <details ref={profile} className="profile-menu" onKeyDown={event => {
      if (event.key !== 'Escape' || !event.currentTarget.open) return;
      event.currentTarget.open = false;
      event.currentTarget.querySelector('summary')?.focus();
    }}>
      <summary aria-label="Menu du compte" className="profile-trigger">{initials}</summary>
      <div className="profile-panel">
        <div><strong>{name}</strong><small>{manager ? 'Manager' : 'Employé'}</small></div>
        <NavLink to="/account/password" onClick={() => { if (profile.current) profile.current.open = false; }}>Modifier mon mot de passe</NavLink>
        <button type="button" onClick={toggleTheme}>Mode {theme === 'dark' ? 'clair' : 'sombre'}</button>
        <button type="button" disabled={logout.isPending} onClick={() => logout.mutate()}>Se déconnecter</button>
        <Feedback error={logout.error} />
      </div>
    </details>
  </div>;
  const date = new Intl.DateTimeFormat('fr-FR', { dateStyle: 'full' }).format(new Date());

  return <div className="workspace-shell">
    <a className="skip-link" href="#main">Aller au contenu</a>
    <aside className={collapsed ? 'module-sidebar is-collapsed' : 'module-sidebar'}>
      <Brand to={home} />
      <Navigation {...navProps} collapsed={collapsed} openGroup={openGroup}
        onExpand={group => { setOpenGroup(group); setCollapsed(false); }} />
      <button className="icon-control sidebar-toggle" type="button"
        title={collapsed ? 'Développer la navigation' : 'Réduire la navigation'}
        aria-label={collapsed ? 'Développer la navigation' : 'Réduire la navigation'}
        aria-expanded={!collapsed} onClick={() => { setOpenGroup(undefined); setCollapsed(!collapsed); }}><NavIcon name="panel" /></button>
    </aside>
    <dialog className="module-drawer" ref={drawer} aria-label="Menu" onClick={event => {
      if (event.target === event.currentTarget) closeDrawer();
    }}>
      <div className="drawer-content">
        <div className="drawer-heading">
          <Brand to={home} />
          <button className="icon-control" type="button" aria-label="Fermer la navigation" onClick={closeDrawer}><NavIcon name="close" /></button>
        </div>
        <Navigation {...navProps} onNavigate={closeDrawer} />
      </div>
    </dialog>
    <main id="main" className="main workspace-main" tabIndex={-1}>
      {onDashboard ? <header className={`app-header dashboard-banner${pharmacyPhotos.dashboard ? ' with-photo' : ''}`}>
        <div className="dashboard-banner-copy">
          <p className="eyebrow">Agent RH · IA générative · IDCC 1996</p>
          <h1>PharmAssist — Tableau de bord RH</h1>
          {dashboard.data && <p>{dashboard.data.pharmacy.nom} · {dashboard.data.pharmacy.ville} · {date}</p>}
        </div>
        {pharmacyPhotos.dashboard && <div className="dashboard-banner-media">
          <img className="dashboard-banner-photo" src={pharmacyPhotos.dashboard} alt="" />
        </div>}
        {controls}
      </header> : <div className="workspace-page-controls">{controls}</div>}
      {onDashboard && dashboard.data && <section className="metrics dashboard-metrics" aria-label="Indicateurs RH">
        <Metric label="Employés" value={dashboard.data.employees} />
        <Metric label="Pharmaciens PDE" value={dashboard.data.pde} />
        <Metric label="Absences ce mois" value={dashboard.data.metrics.absences_ce_mois} tone="orange" />
        <Metric label="Alertes actives" value={dashboard.data.metrics.alertes_actives} tone="red" />
      </section>}
      <Routes>
        {manager ? <>
          <Route path="/" element={<Dashboard user={user} />} />
          <Route path="/employees" element={<Team />} />
          <Route path="/employees/accounts" element={<Accounts />} />
          <Route path="/absences" element={<Leave />} />
          <Route path="/planning" element={<Planning />} />
          <Route path="/planning/exchanges" element={<Exchanges manager />} />
          <Route path="/attendance" element={<Attendance manager />} />
          <Route path="/documents" element={<Documents manager />} />
          <Route path="/compliance" element={<Compliance />} />
          <Route path="/compliance/alerts" element={<Alerts />} />
          <Route path="/history" element={<History />} />
          <Route path="/team" element={<Navigate replace to={`/employees${location.search}`} />} />
          <Route path="/accounts" element={<Navigate replace to="/employees/accounts" />} />
          <Route path="/alerts" element={<Navigate replace to="/compliance/alerts" />} />
          <Route path="/exchanges" element={<Navigate replace to="/planning/exchanges" />} />
        </> : <>
          <Route path="/portal" element={<Portal user={user} />} />
          <Route path="/exchanges" element={<Exchanges manager={false} />} />
          <Route path="/attendance" element={<Attendance manager={false} />} />
          <Route path="/documents" element={<Documents manager={false} />} />
        </>}
        <Route path="/chat" element={<Chat user={user} />} />
        <Route path="/account/password" element={<PasswordSetup />} />
        <Route path="*" element={<Navigate replace to={home} />} />
      </Routes>
    </main>
  </div>;
}
