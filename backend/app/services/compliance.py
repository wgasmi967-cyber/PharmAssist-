"""Existing rule calculations exposed for current operational state."""
from app.services.base import Service


def compliance_report(repository):
    """Run existing checks on current state; coverage remains a reference metric."""
    rules = repository.rules()
    store = repository.load_store()
    rules.planning, rules.absences = store['planning'], store['absences']
    for employee in rules.employees:
        employee['jours_conge_restants'] = store['employes_soldes'][employee['nom']]
    report = rules.run_full_compliance_check()
    groups = [
        ('pde', 'Présence d’un pharmacien PDE', {'PDE_PRESENT', 'PDE_ABSENT'}),
        ('heures', 'Heures hebdomadaires', {'HEURES_OK', 'DEPASSEMENT_HEURES', 'SOUS_PLANIFIE'}),
        ('absences', 'Couverture des absences', {'ABSENCE_COUVERTE', 'ABSENCE_NON_COUVERTE', 'REMPLACANT_NON_QUALIFIE'}),
        ('conges', 'Soldes de congés', {'CONGES_OK', 'CONGES_EPUISES', 'CONGES_CRITIQUES'}),
        ('disponibilites', 'Disponibilités', {'HORS_DISPONIBILITE'}),
        ('couverture', 'Couverture hebdomadaire', {'COUVERTURE_OK', 'COUVERTURE_CRITIQUE', 'COUVERTURE_INSUFFISANTE'}),
    ]
    report['regles'] = []
    for rule_id, label, codes in groups:
        checks = [check for check in report['toutes_verifications'] if check['code'] in codes]
        for check in checks:
            details = check['details']
            names = [details[key] for key in ('employe', 'employe_absent', 'remplacant') if key in details]
            names += details.get('equipe_presente', []) + details.get('pde', [])
            check['employees'] = [{'id': e['id'], 'nom': e['nom']} for e in rules.employees if e['nom'] in names]
            check['shifts'] = []
            if 'shift' in details:
                check['shifts'] = [{'jour': details['jour'], 'shift': details['shift']}]
            elif rule_id in {'heures', 'disponibilites'}:
                check['shifts'] = [
                    {'jour': day, 'shift': shift}
                    for day, shifts in rules.planning.items()
                    if 'jour' not in details or day == details['jour']
                    for shift, team in shifts.items() if any(name in team for name in names)
                ]
        level = 'rouge' if any(c['niveau'] == 'rouge' for c in checks) else (
            'orange' if any(c['niveau'] == 'orange' for c in checks) else 'vert')
        report['regles'].append({
            'id': rule_id, 'libelle': label, 'niveau': level,
            'source': 'baseline' if rule_id == 'couverture' else 'current',
            'verifications': checks,
        })
    return report


class ComplianceService(Service):
    def handle_run_compliance_check(self) -> dict:
        rapport = compliance_report(self.repository)
        r = rapport["rapport"]
        return {
            "score_conformite": r["score_conformite"],
            "violations_critiques": len(rapport["violations_critiques"]),
            "violations_mineures": len(rapport["violations_mineures"]),
            "details_critiques": [v["message"] for v in rapport["violations_critiques"]],
            "details_mineures": [v["message"] for v in rapport["violations_mineures"]],
            "regles": rapport['regles'],
        }

