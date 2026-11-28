import { useQuery } from '@tanstack/react-query';
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { api } from '../../services/api';
import type { Dashboard as DashboardData, Identity } from '../../types/domain';
import { Card, LoadState } from '../../components/ui';
import { ComplianceCenter } from '../compliance/Compliance';
import { Chat } from '../chat/Chat';

const dashboardActions = [
  { label: 'Analyser le planning', message: 'Depuis le tableau de bord, consulte le planning courant et les résultats des règles de conformité. Analyse les points à traiter, sans modifier les données.' },
  { label: 'Expliquer les violations de conformité', message: 'Depuis le tableau de bord, consulte les résultats des règles et explique les violations courantes, leur gravité, les employés et créneaux concernés. Distingue les métriques de référence. Réponds sans modifier les données.' },
  { label: 'Identifier les conflits', message: 'Depuis le tableau de bord, consulte le planning courant, les absences et les résultats des règles. Identifie les conflits de disponibilités, heures, PDE et absences. Précise les limites des règles existantes, sans modifier les données.' },
  { label: 'Proposer des solutions', message: 'Depuis le tableau de bord, consulte le planning courant, les absences et les résultats des règles. Propose des solutions aux violations. Pour une proposition de planning, fais une simulation sans remplacer le planning actuel. Ne suppose aucune disponibilité non fournie par les outils et précise les limites. Recommandations seulement, sans modifier les données.' },
  { label: 'Résumer les absences', message: 'Depuis le tableau de bord, consulte et résume les absences enregistrées par date, employé, statut et remplacement. Respecte les dates réelles des données, sans modifier les données.' },
];

export function StaffingChart({ staffing }: { staffing: DashboardData['staffing'] }) {
  return <div className="chart"><ResponsiveContainer width="100%" height="100%"><BarChart data={staffing}>
    <CartesianGrid strokeDasharray="3 3" vertical={false} />
    <XAxis dataKey="jour" />
    <YAxis allowDecimals={false} />
    <Tooltip />
    <Legend />
    <Bar dataKey="matin" name="Matin" fill="var(--accent)" radius={[4, 4, 0, 0]} />
    <Bar dataKey="apres_midi" name="Après-midi" fill="var(--blue)" radius={[4, 4, 0, 0]} />
  </BarChart></ResponsiveContainer></div>;
}

export function HoursGauge({ planned, legal }: { planned: number; legal: number }) {
  const ratio = legal > 0 ? Math.max(0, Math.min(1, planned / legal)) : 0;
  const circumference = 251.3;
  return <div className="hours-gauge">
    <svg viewBox="0 0 200 120" role="img" aria-label={`${planned} heures planifiées sur ${legal} heures légales`}>
      <path d="M 20 100 A 80 80 0 0 1 180 100" className="gauge-track" />
      <path d="M 20 100 A 80 80 0 0 1 180 100" className="gauge-value" strokeDasharray={circumference} strokeDashoffset={circumference * (1 - ratio)} />
      <text x="100" y="82" className="gauge-number">{planned} h</text>
      <text x="100" y="103" className="gauge-caption">sur {legal} h légales</text>
    </svg>
  </div>;
}

export function Dashboard({ user }: { user: Identity }) {
  const query = useQuery({ queryKey: ['dashboard'], queryFn: () => api<DashboardData>('/dashboard') });
  if (!query.data) return <LoadState pending={query.isPending} error={query.error} />;
  const d = query.data;
  return <section className="dashboard-content" aria-label="Vue d’ensemble RH">
    <h2 className="section-title">Vue d’ensemble RH</h2>
    <div className="grid-two dashboard-overview">
      <ComplianceCenter />
      <Card title="Heures planifiées vs légales · référence">
        <HoursGauge planned={d.metrics.heures_planifiees_semaine} legal={d.metrics.heures_legales_semaine} />
      </Card>
    </div>
    <Card><Chat user={user} embedded contextualActions={dashboardActions} /></Card>
  </section>;
}
