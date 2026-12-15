import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { api } from '../../services/api';
import type { Compliance as Report, ComplianceLevel } from '../../types/domain';
import { Card, LoadState, PageHeader } from '../../components/ui';

const levels: Record<ComplianceLevel, string> = { vert: 'Conforme', orange: 'Avertissement', rouge: 'Critique' };
const detailLabels: Record<string, string> = {
  jour: 'Jour', shift: 'Créneau', equipe_presente: 'Équipe présente', pde: 'Pharmaciens PDE',
  employe: 'Employé', employe_absent: 'Employé absent', remplacant: 'Remplaçant', date: 'Date',
  heures_planifiees: 'Heures planifiées', heures_contrat: 'Heures contractuelles', limite: 'Limite',
  type_absence: 'Type d’absence', statut: 'Statut', pde_requis: 'PDE requis', solde: 'Solde (jours)',
  disponibilites: 'Disponibilités', taux: 'Taux (%)', seuil: 'Seuil (%)', seuil_recommande: 'Seuil recommandé (%)',
};

export function ComplianceCenter({ dashboard = false }: { dashboard?: boolean }) {
  const query = useQuery({ queryKey: ['compliance'], queryFn: () => api<Report>('/compliance') });
  return <Card>
    <header className="compliance-heading">
      <h2>Centre de conformité</h2>
      {dashboard && <Link to="/compliance">Consulter les règles <span aria-hidden="true">→</span></Link>}
    </header>
    <LoadState pending={query.isPending} error={query.error} />
    {query.data && <>
      {!dashboard && <p className="note">Analyse du planning, des absences et des soldes courants : {query.data.rapport.date_analyse}.</p>}
      {query.data.regles.map(rule => <details key={rule.id} className={`compliance-rule notice ${rule.niveau}`}>
        <summary><strong>{rule.libelle}</strong><span className="compliance-badges">
          <span className="badge">{levels[rule.niveau]}</span>
          {rule.source === 'baseline' && <span className="badge">Référence</span>}
        </span></summary>
        {rule.source === 'baseline' && <p className="note">Données de référence : taux enregistré du prototype, indépendant du planning courant.</p>}
        {!rule.verifications.length && <p>Aucune anomalie détectée par cette règle.</p>}
        {rule.verifications.map((check, index) => <article className={`compliance-check ${check.niveau}`} key={`${check.code}-${index}`}>
          <h3>{levels[check.niveau]} · {check.code}</h3>
          <p>{check.message}</p>
          <dl className="compliance-details">{Object.entries(check.details).map(([key, value]) => <div key={key}>
            <dt>{detailLabels[key] || key}</dt>
            <dd>{Array.isArray(value) ? value.join(', ') || 'Aucun' : typeof value === 'boolean' ? value ? 'Oui' : 'Non' : String(value ?? '—')}</dd>
          </div>)}</dl>
          <div className="actions">
            {check.employees.map(employee => <Link className="button" key={employee.id} to={`/employees?employe=${employee.id}`}>{employee.nom}</Link>)}
            {check.shifts.map(slot => <Link className="button" key={`${slot.jour}-${slot.shift}`} to={`/planning?${new URLSearchParams({ jour: slot.jour, shift: slot.shift })}`}>
              {slot.jour} · {slot.shift === 'matin' ? 'Matin' : 'Après-midi'}
            </Link>)}
          </div>
        </article>)}
      </details>)}
    </>}
  </Card>;
}

export function Compliance() {
  return <><PageHeader eyebrow="Pilotage RH" title="Conformité"
    description="Résultats des règles métier et éléments à examiner." /><ComplianceCenter />
    <a className="button" href="/api/reports/conformite.pdf">Exporter le rapport PDF de référence</a>
  </>;
}
