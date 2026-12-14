import { Fragment } from 'react';
import { NavLink, useLocation } from 'react-router-dom';
import logo from '../../assets/pharmacy logo.svg';

const icons = {
  dashboard: 'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
  people: 'M12 8a3 3 0 1 1-6 0 3 3 0 0 1 6 0ZM3 20v-2a6 6 0 0 1 12 0v2M17 5a3 3 0 0 1 0 6m1 4a5 5 0 0 1 3 5',
  calendar: 'M3 6h18v15H3zM7 3v5m10-5v5M3 11h18m-13 5h2m4 0h2',
  clock: 'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0Zm-9-5v5l3 2',
  shield: 'M12 3l8 3v6c0 5-8 9-8 9s-8-4-8-9V6zM8 12l3 3 5-6',
  spark: 'M12 3l2.5 6.5L21 12l-6.5 2.5L12 21l-2.5-6.5L3 12l6.5-2.5z',
  history: 'M4 11a9 9 0 1 1 3 8M4 4v7h7m1-4v5l3 2',
  menu: 'M3 6h18M3 12h18M3 18h18',
  panel: 'M3 4h18v16H3zM9 4v16m7-11-3 3 3 3',
  close: 'm6 6 12 12M18 6 6 18',
  exchange: 'M3 7h17l-4-4m4 14H3l4 4',
  document: 'M5 3h10l4 4v14H5zM14 3v5h5M8 12h8M8 16h8',
};
type IconName = keyof typeof icons;

export function NavIcon({ name }: { name: IconName }) {
  return <svg className="nav-icon" width="20" height="20" viewBox="0 0 24 24"
    fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d={icons[name]} />
  </svg>;
}

type LinkItem = { path: string; label: string; icon?: IconName };
type Group = { label: string; icon: IconName; expanded?: boolean; children: LinkItem[] };
const managerLinks: (LinkItem | Group)[] = [
  { path: '/', label: 'Tableau de bord', icon: 'dashboard' },
  { label: 'Employés', icon: 'people', expanded: true, children: [
    { path: '/employees', label: 'Annuaire' }, { path: '/employees/accounts', label: 'Comptes et accès' },
  ] },
  { path: '/absences', label: 'Absences et congés', icon: 'calendar' },
  { label: 'Planning', icon: 'calendar', expanded: true, children: [
    { path: '/planning', label: 'Planning hebdomadaire' }, { path: '/planning/exchanges', label: 'Échanges de shifts' },
  ] },
  { path: '/attendance', label: 'Présences', icon: 'clock' },
  { path: '/documents', label: 'Documents RH', icon: 'document' },
  { label: 'Conformité', icon: 'shield', children: [
    { path: '/compliance', label: 'Règles métier' }, { path: '/compliance/alerts', label: 'Alertes' },
  ] },
  { path: '/chat', label: 'Assistant RH', icon: 'spark' },
  { path: '/history', label: 'Historique', icon: 'history' },
];
const employeeLinks: LinkItem[] = [
  { path: '/portal', label: 'Mon espace', icon: 'dashboard' },
  { path: '/chat', label: 'Mon assistant RH', icon: 'spark' },
  { path: '/exchanges', label: 'Échanges', icon: 'exchange' },
  { path: '/attendance', label: 'Pointages', icon: 'clock' },
  { path: '/documents', label: 'Mes documents', icon: 'document' },
];

export function Brand({ to }: { to?: string }) {
  const content = <><img src={logo} width="38" height="38" alt="" /><span className="brand-text">PharmAssist</span></>;
  return to ? <NavLink className="brand app-brand" to={to} aria-label="PharmAssist">{content}</NavLink>
    : <div className="brand app-brand">{content}</div>;
}

type NavigationProps = {
  manager: boolean;
  pendingExchanges: number;
  collapsed?: boolean;
  openGroup?: string;
  onExpand?: (group: string) => void;
  onNavigate?: () => void;
};

export function Navigation({ manager, pendingExchanges, collapsed, openGroup, onExpand, onNavigate }: NavigationProps) {
  const { pathname } = useLocation();
  const badge = (count: number) => count > 0
    ? <span className="nav-count"><span className="visually-hidden">À examiner </span>{count}</span> : null;
  const link = ({ path, label, icon }: LinkItem) => <NavLink end to={path} key={path}
    title={label} aria-label={label + (path === '/planning/exchanges' && pendingExchanges ? `, ${pendingExchanges} à examiner` : '')}
    onClick={onNavigate}>
    {icon && <NavIcon name={icon} />}
    <span className="nav-text">{label}</span>
    {path === '/planning/exchanges' && badge(pendingExchanges)}
  </NavLink>;

  return <nav className="module-nav" aria-label="Navigation principale">
    {!collapsed && <span className="module-nav-label">Espace de travail</span>}
    {(manager ? managerLinks : employeeLinks).map(item => {
      if ('path' in item) return manager && !collapsed && item.path === '/chat'
        ? <Fragment key={item.path}><span className="module-nav-label">Outils</span>{link(item)}</Fragment>
        : link(item);
      const active = item.children.some(child => child.path === pathname);
      if (collapsed) return <button type="button" key={item.label} title={item.label} aria-label={item.label}
        className={active ? 'active' : undefined} onClick={() => onExpand?.(item.label)}>
        <NavIcon name={item.icon} />
      </button>;
      return <details key={item.label + active} open={active || item.expanded || item.label === openGroup}>
        <summary className={active ? 'active' : undefined}><NavIcon name={item.icon} />
          <span className="nav-text">{item.label}</span><span className="nav-chevron" aria-hidden="true">⌄</span>
        </summary>
        <div className="module-children">{item.children.map(link)}</div>
      </details>;
    })}
  </nav>;
}
