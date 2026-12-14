import type { Identity } from '../../types/domain';
import { Card } from '../../components/ui';
import { ComplianceCenter } from '../compliance/Compliance';
import { Chat } from '../chat/Chat';

const dashboardActions = [
  { label: 'Analyser le planning', message: 'Depuis le tableau de bord, consulte le planning courant et les résultats des règles de conformité. Analyse les points à traiter, sans modifier les données.' },
  { label: 'Expliquer les violations de conformité', message: 'Depuis le tableau de bord, consulte les résultats des règles et explique les violations courantes, leur gravité, les employés et créneaux concernés. Distingue les métriques de référence. Réponds sans modifier les données.' },
  { label: 'Identifier les conflits', message: 'Depuis le tableau de bord, consulte le planning courant, les absences et les résultats des règles. Identifie les conflits de disponibilités, heures, PDE et absences. Précise les limites des règles existantes, sans modifier les données.' },
  { label: 'Proposer des solutions', message: 'Depuis le tableau de bord, consulte le planning courant, les absences et les résultats des règles. Propose des solutions aux violations. Pour une proposition de planning, fais une simulation sans remplacer le planning actuel. Ne suppose aucune disponibilité non fournie par les outils et précise les limites. Recommandations seulement, sans modifier les données.' },
  { label: 'Résumer les absences', message: 'Depuis le tableau de bord, consulte et résume les absences enregistrées par date, employé, statut et remplacement. Respecte les dates réelles des données, sans modifier les données.' },
];

export function Dashboard({ user }: { user: Identity }) {
  return <section className="dashboard-content" aria-label="Vue d’ensemble RH">
    <ComplianceCenter dashboard />
    <Card><Chat user={user} embedded contextualActions={dashboardActions} /></Card>
  </section>;
}
