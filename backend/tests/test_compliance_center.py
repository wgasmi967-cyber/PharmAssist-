import unittest

from app.services.compliance import compliance_report, ComplianceService
from test_parity import MemoryRepository


class ComplianceCenterTests(unittest.TestCase):
    def test_current_changes_reach_center_and_agent_without_mutating_baseline(self):
        repo = MemoryRepository()
        repo.state['planning']['lundi']['matin'] = ['Marie Leroy']
        repo.state['employes_soldes']['Marie Leroy'] = 0
        repo.state['absences'] = [{
            'employe': 'Marie Leroy', 'date': '2025-03-24', 'type': 'Maladie',
            'statut': 'En attente', 'remplacant': None,
        }]
        report = compliance_report(repo)
        rules = {rule['id']: rule for rule in report['regles']}
        self.assertEqual(len(rules), 6)
        self.assertEqual(rules['pde']['niveau'], 'rouge')
        violation = next(r for r in rules['pde']['verifications'] if r['code'] == 'PDE_ABSENT')
        self.assertEqual(violation['employees'], [{'id': 3, 'nom': 'Marie Leroy'}])
        self.assertEqual(violation['shifts'], [{'jour': 'lundi', 'shift': 'matin'}])
        self.assertTrue(any(r['code'] == 'CONGES_EPUISES' for r in rules['conges']['verifications']))
        self.assertEqual(len(rules['absences']['verifications']), 1)
        self.assertEqual(rules['couverture']['source'], 'baseline')
        self.assertTrue(all(r['source'] == 'current' for r in report['regles'] if r['id'] != 'couverture'))
        agent = ComplianceService(repo).handle_run_compliance_check()
        self.assertTrue(any('Marie Leroy' in detail for detail in agent['details_critiques']))
        self.assertEqual(len(agent['regles']), 6)
        self.assertFalse(any(r['code'] == 'CONGES_EPUISES' for r in repo.rules().check_conges_payes()))

    def test_no_availability_conflicts_is_compliant_and_weekly_results_link_shifts(self):
        repo = MemoryRepository()
        repo.state['planning'] = {'lundi': {'matin': ['Sophie Martin'], 'apres_midi': []}}
        repo.state['absences'] = []
        report = compliance_report(repo)
        rules = {rule['id']: rule for rule in report['regles']}
        self.assertEqual(rules['disponibilites']['niveau'], 'vert')
        self.assertEqual(rules['absences']['niveau'], 'vert')
        self.assertEqual(rules['heures']['niveau'], 'orange')
        sophie = next(r for r in rules['heures']['verifications'] if r['details']['employe'] == 'Sophie Martin')
        self.assertEqual(sophie['shifts'], [{'jour': 'lundi', 'shift': 'matin'}])


if __name__ == '__main__':
    unittest.main()
