"""Run against the read-only prototype without importing Streamlit or its provider."""
import ast
import copy
import importlib.util
import json
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
SOURCE = BACKEND.parent.parent / "Pharma_ai"

from app.db import defaults
from app.repositories.helpers import StoreHelpers
from app.rules.engine import RulesEngine
from app.services.planning import PlanningService
from app.services.leave import LeaveService
from app.services.employees import EmployeesService
from app.services.compliance import ComplianceService
from app.agent.prompts import Prompts


def clean(value):
    if isinstance(value, dict):
        return {k: clean(v) for k, v in value.items() if k not in {"timestamp", "date_analyse"}}
    if isinstance(value, list):
        return [clean(v) for v in value]
    return value


def default_state():
    return {"planning": copy.deepcopy(defaults.PLANNING_SEMAINE), "absences": copy.deepcopy(defaults.ABSENCES),
            "employes_soldes": {e["nom"]: e["jours_conge_restants"] for e in defaults.EMPLOYES},
            "planning_reference": {}, "notifications": [], "historique_actions": []}


class MemoryRepository(StoreHelpers):
    """JSON serialization boundary without touching the source store on disk."""
    def __init__(self, state=None):
        self.state = copy.deepcopy(state if state is not None else default_state())

    def lock(self):
        return self

    def load_store(self):
        return json.loads(json.dumps(self.state))

    def save_store(self, state):
        self.state = json.loads(json.dumps(state))

    def employees(self):
        return copy.deepcopy(defaults.EMPLOYES)

    def rules(self):
        return RulesEngine(self.employees(), copy.deepcopy(defaults.PLANNING_SEMAINE),
                           copy.deepcopy(defaults.ABSENCES), defaults.METRIQUES.copy(), defaults.PHARMACIE.copy())

    def context(self):
        return defaults.get_contexte_complet()


def load_source(name):
    module = types.ModuleType(name)
    path = SOURCE / (name + ".py")
    exec(compile(path.read_text(encoding="utf-8"), str(path), "exec"), module.__dict__)
    return module


@unittest.skipUnless(SOURCE.is_dir(), "Read-only prototype not present; run local parity check beside Pharma_ai")
class PrototypeParity(unittest.TestCase):
    def setUp(self):
        self.source_repo, self.target_repo = MemoryRepository(), MemoryRepository()
        self.modules = patch.dict(sys.modules, {"data": defaults})
        self.modules.start()
        self.addCleanup(self.modules.stop)
        self.source_rules = load_source("Rulesengine")
        source_store = load_source("store")
        source_store.load_store = self.source_repo.load_store
        source_store.save_store = self.source_repo.save_store
        self.bindings = patch.dict(sys.modules, {"Rulesengine": self.source_rules, "store": source_store})
        self.bindings.start()
        self.addCleanup(self.bindings.stop)
        self.source_tools = load_source("tools")

    def compare(self, cls, name, **kwargs):
        expected = getattr(self.source_tools, "handle_" + name)(**kwargs)
        actual = getattr(cls(self.target_repo), "handle_" + name)(**kwargs)
        self.assertEqual(clean(expected), clean(actual))
        self.assertEqual(clean(self.source_repo.state), clean(self.target_repo.state))
        return actual

    def test_all_six_rules_and_report_match(self):
        rules = self.target_repo.rules()
        for name in ["check_pde_presence", "check_heures_semaine", "check_absences_couvertes",
                     "check_conges_payes", "check_disponibilites", "check_taux_couverture", "run_full_compliance_check"]:
            with self.subTest(rule=name):
                self.assertEqual(clean(getattr(self.source_rules, name)()), clean(getattr(rules, name)()))

    def test_replacement_ranking_matches_for_all_employees_days_shifts(self):
        rules = self.target_repo.rules()
        for employee in defaults.EMPLOYES:
            for day in [*defaults.PLANNING_SEMAINE, "dimanche"]:
                for shift in ["matin", "apres_midi"]:
                    args = (employee["nom"], day, shift)
                    self.assertEqual(self.source_rules.suggest_replacement(*args), rules.suggest_replacement(*args))

    def test_generator_preview_commit_reference_roundtrip(self):
        self.compare(PlanningService, "get_planning")
        self.compare(PlanningService, "get_planning", jour="lundi")
        self.compare(PlanningService, "apply_reference_planning")
        self.compare(PlanningService, "generate_planning", remplacer_existant=False)
        self.compare(PlanningService, "generate_planning", remplacer_existant=True)
        self.compare(PlanningService, "save_planning_as_reference")
        self.compare(PlanningService, "apply_reference_planning")

    def test_manual_planning_checks_and_notifications(self):
        for arguments in [
            dict(employe="Sophie Martin", jour="lundi", shift="matin", action="retirer"),
            dict(employe="Karim Benali", jour="lundi", shift="matin", action="ajouter"),
            dict(employe="Pierre Moreau", jour="lundi", shift="matin", action="ajouter"),
            dict(employe="Sophie Martin", jour="lundi", shift="matin", action="retirer"),
            dict(employe="inconnu", jour="lundi", shift="matin", action="ajouter"),
        ]:
            self.compare(PlanningService, "modify_planning", **arguments)

    def test_leave_approval_duplicate_rejection_and_balance(self):
        args = dict(employe="Karim Benali", date="2025-03-20")
        self.compare(LeaveService, "create_absence", **args, type_absence="Congé payé")
        self.compare(LeaveService, "create_absence", **args, type_absence="Congé payé")
        self.compare(LeaveService, "approve_absence", **args)
        self.compare(LeaveService, "approve_absence", **args)
        self.compare(LeaveService, "reject_absence", **args, motif="Test")
        self.compare(LeaveService, "get_absences", statut="Validée")
        self.assertEqual(self.target_repo.state["employes_soldes"]["Karim Benali"], 9)
        self.assertEqual(self.target_repo.state["historique_actions"][0]["details"]["statut"], "En attente")

    def test_rejected_pending_absence_and_employee_view(self):
        self.compare(LeaveService, "reject_absence", employe="Karim Benali", date="2025-03-10", motif="Effectif")
        self.compare(EmployeesService, "get_employee_schedule", employe="Karim Benali")
        self.compare(EmployeesService, "get_notifications", employe="Karim Benali")
        # Current-state compliance is covered separately; engine parity stays above.

    def test_imported_json_balance_and_state_match_source(self):
        state = json.loads((SOURCE / "pharmassist_store.json").read_text(encoding="utf-8"))
        self.source_repo.save_store(state)
        self.target_repo.save_store(state)
        self.compare(EmployeesService, "get_employee_schedule", employe="Karim Benali")
        self.compare(LeaveService, "approve_absence", employe="Karim Benali", date="2025-03-15")
        self.assertEqual(self.target_repo.state["employes_soldes"]["Karim Benali"], 8)
        self.compare(PlanningService, "save_planning_as_reference")
        self.compare(PlanningService, "generate_planning", remplacer_existant=True)
        self.compare(PlanningService, "apply_reference_planning")

    def test_agent_prompt_text_preserved(self):
        source = ast.parse((SOURCE / "agent.py").read_text(encoding="utf-8"))
        functions = [n for n in source.body if isinstance(n, ast.FunctionDef) and n.name.startswith("_build_")]
        namespace = {"get_contexte_complet": defaults.get_contexte_complet,
                     "get_summary_for_chatbot": self.source_rules.get_summary_for_chatbot}
        exec(compile(ast.Module(body=functions, type_ignores=[]), "source-prompts", "exec"), namespace)
        prompt = Prompts(self.target_repo)
        self.assertIn("Marie Leroy", prompt._build_employee_prompt("Marie Leroy"))
        self.assertNotIn(defaults.get_contexte_complet(), prompt._build_manager_prompt())
        self.assertIn('"prompt_version": "3"', prompt._build_manager_prompt())


class RuleBoundaries(unittest.TestCase):
    def test_database_context_formatter_preserves_original_prompt_data(self):
        from app.agent.context import build_context
        self.assertEqual(defaults.get_contexte_complet(), build_context(defaults.PHARMACIE,
            defaults.EMPLOYES, defaults.PLANNING_SEMAINE, defaults.ABSENCES, defaults.ALERTES, defaults.METRIQUES))

    def test_coverage_thresholds(self):
        for value, code in [(84, "COUVERTURE_CRITIQUE"), (85, "COUVERTURE_INSUFFISANTE"),
                            (94, "COUVERTURE_INSUFFISANTE"), (95, "COUVERTURE_OK")]:
            rules = MemoryRepository().rules()
            rules.metrics["taux_couverture"] = value
            self.assertEqual(rules.check_taux_couverture()[0]["code"], code)

    def test_leave_thresholds(self):
        for balance, code in [(0, "CONGES_EPUISES"), (1, "CONGES_CRITIQUES"), (3, "CONGES_CRITIQUES"), (4, "CONGES_OK")]:
            rules = MemoryRepository().rules()
            rules.employees = [{"nom": "Test", "jours_conge_restants": balance}]
            self.assertEqual(rules.check_conges_payes()[0]["code"], code)

    def test_hour_boundaries_and_contract_floor(self):
        for count, contract, code in [(9, 35, "DEPASSEMENT_HEURES"), (7, 35, "HEURES_OK"), (6, 35, "SOUS_PLANIFIE"), (5, 28, "SOUS_PLANIFIE")]:
            rules = MemoryRepository().rules()
            rules.employees = [{"nom": "Test", "heures_semaine": contract}]
            rules.planning = {str(i): {"matin": ["Test"]} for i in range(count)}
            self.assertEqual(rules.check_heures_semaine()[0]["code"], code)

    def test_zero_balance_blocks_paid_leave_but_not_sickness(self):
        repo = MemoryRepository()
        repo.state["employes_soldes"]["Marie Leroy"] = 0
        service = LeaveService(repo)
        self.assertFalse(service.handle_create_absence("Marie Leroy", "2025-03-21", "Congé payé")["succes"])
        self.assertTrue(service.handle_create_absence("Marie Leroy", "2025-03-21", "Maladie")["succes"])


if __name__ == "__main__":
    unittest.main()
