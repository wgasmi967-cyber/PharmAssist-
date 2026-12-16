import json
import unittest

from jsonschema import Draft202012Validator

from app.agent.tool_schemas import TOOLS_SCHEMA
from app.db import defaults
from app.services.compliance import ComplianceService
from app.services.dashboard import dashboard
from app.services.employees import EmployeesService
from app.services.leave import LeaveService
from app.services.planning import PlanningService
from app.services.dispatch import (
    AccessDenied,
    Dispatcher,
    InvalidArguments,
    SERVICES,
)
from test_parity import MemoryRepository


class RecordingSession:
    def __init__(self):
        self.info = {"actor": {"id": 7, "username": "manager", "role": "manager", "source": "test"}}
        self.added = []

    def add(self, value):
        self.added.append(value)


class DashboardMemoryRepository(MemoryRepository):
    def metadata(self):
        return {
            "pharmacy": defaults.PHARMACIE,
            "metrics": defaults.METRIQUES,
        }

    def planning(self, scope):
        self.asserted_scope = scope
        return self.load_store()["planning"]


class ServiceUnitTests(unittest.TestCase):
    def setUp(self):
        self.repository = MemoryRepository()

    def test_agent_source_cannot_execute_leave_write_without_confirmation(self):
        self.repository.db = RecordingSession()
        self.repository.db.info["actor"]["source"] = "agent"

        with self.assertRaises(AccessDenied):
            Dispatcher(self.repository, "manager").execute(
                "approve_absence", {"employe": "Karim Benali", "date": "2025-03-10"}
            )

    def test_planning_preview_does_not_persist_and_has_a_pde_per_shift(self):
        before = self.repository.load_store()

        result = PlanningService(self.repository).handle_generate_planning(False)

        self.assertTrue(result["succes"])
        self.assertEqual(self.repository.load_store(), before)
        pde_names = {employee["nom"] for employee in defaults.EMPLOYES if employee["qualifie"]}
        for shifts in result["planning"].values():
            for team in shifts.values():
                self.assertTrue(pde_names.intersection(team))

    def test_planning_rejects_removing_the_only_pde_without_changing_state(self):
        before = self.repository.load_store()

        result = PlanningService(self.repository).handle_modify_planning(
            "Thomas Dupont", "mardi", "matin", "retirer"
        )

        self.assertFalse(result["succes"])
        self.assertIn("seul PDE", result["erreur"])
        self.assertEqual(self.repository.load_store(), before)

    def test_paid_absence_is_deducted_once_and_duplicate_requests_are_rejected(self):
        service = LeaveService(self.repository)
        created = service.handle_create_absence("Karim Benali", "2025-03-25", "Congé payé")
        duplicate = service.handle_create_absence("Karim Benali", "2025-03-25", "Congé payé")
        approved = service.handle_approve_absence("Karim Benali", "2025-03-25")
        approved_again = service.handle_approve_absence("Karim Benali", "2025-03-25")

        self.assertTrue(created["succes"])
        self.assertFalse(duplicate["succes"])
        self.assertTrue(approved["succes"])
        self.assertEqual(approved["solde_apres_deduction"], 9)
        self.assertFalse(approved_again["succes"])
        self.assertEqual(self.repository.load_store()["employes_soldes"]["Karim Benali"], 9)

    def test_rejection_records_motif_notifies_employee_and_filters_status(self):
        service = LeaveService(self.repository)
        rejected = service.handle_reject_absence("Karim Benali", "2025-03-10", "Effectif")
        filtered = service.handle_get_absences("Refusée")
        notifications = self.repository.get_notifications("Karim Benali")

        self.assertTrue(rejected["succes"])
        self.assertEqual(rejected["absence"]["motif_refus"], "Effectif")
        self.assertEqual(filtered["total"], 1)
        self.assertEqual(filtered["absences"][0]["statut"], "Refusée")
        self.assertTrue(any("Effectif" in item["message"] for item in notifications))

    def test_rejected_paid_absence_cannot_be_approved(self):
        service = LeaveService(self.repository)
        created = service.handle_create_absence("Karim Benali", "2025-03-25", "Congé payé")
        rejected = service.handle_reject_absence("Karim Benali", "2025-03-25", "Effectif")
        state_after_rejection = self.repository.load_store()

        approval = service.handle_approve_absence("Karim Benali", "2025-03-25")

        self.assertTrue(created["succes"])
        self.assertTrue(rejected["succes"])
        self.assertFalse(approval["succes"])
        self.assertIn("pas en attente", approval["erreur"])
        self.assertEqual(self.repository.load_store(), state_after_rejection)

    def test_repeated_rejection_does_not_duplicate_side_effects(self):
        service = LeaveService(self.repository)
        created = service.handle_create_absence("Karim Benali", "2025-03-25", "Congé payé")
        first_rejection = service.handle_reject_absence("Karim Benali", "2025-03-25", "Effectif")
        state_after_rejection = self.repository.load_store()

        repeated_rejection = service.handle_reject_absence("Karim Benali", "2025-03-25", "Autre motif")

        self.assertTrue(created["succes"])
        self.assertTrue(first_rejection["succes"])
        self.assertFalse(repeated_rejection["succes"])
        self.assertIn("pas en attente", repeated_rejection["erreur"])
        self.assertEqual(self.repository.load_store(), state_after_rejection)

    def test_employee_schedule_and_notifications_are_scoped_to_employee(self):
        self.repository.add_notification(
            self.repository.state, "Marie Leroy", "Synthetic personal notice", "info"
        )
        self.repository.add_notification(
            self.repository.state, "TOUS", "Synthetic team notice", "info"
        )
        self.repository.add_notification(
            self.repository.state, "Julie Bernard", "Other employee notice", "info"
        )
        self.repository.save_store(self.repository.state)

        schedule = EmployeesService(self.repository).handle_get_employee_schedule("Marie Leroy")
        notices = EmployeesService(self.repository).handle_get_notifications("Marie Leroy")

        self.assertEqual(schedule["employe"], "Marie Leroy")
        self.assertNotIn("planning", schedule)
        self.assertTrue(all(item["employe"] == "Marie Leroy" for item in schedule["mes_absences"]))
        self.assertEqual(notices["non_lues"], 2)
        self.assertTrue(all(item["destinataire"] in {"Marie Leroy", "TOUS"} for item in notices["notifications"]))

    def test_notification_read_marks_only_employee_and_team_messages(self):
        self.repository.add_notification(self.repository.state, "Marie Leroy", "Personal", "info")
        self.repository.add_notification(self.repository.state, "TOUS", "Team", "info")
        self.repository.add_notification(self.repository.state, "Julie Bernard", "Other", "info")
        self.repository.save_store(self.repository.state)

        self.repository.mark_notifications_read("Marie Leroy")
        notifications = self.repository.load_store()["notifications"]

        self.assertEqual([item["lu"] for item in notifications], [True, True, False])

    def test_compliance_service_returns_summary_counts_and_details(self):
        result = ComplianceService(self.repository).handle_run_compliance_check()

        self.assertEqual(
            set(result),
            {
                "score_conformite",
                "violations_critiques",
                "violations_mineures",
                "details_critiques",
                "details_mineures",
                "regles",
            },
        )
        self.assertEqual(result["violations_critiques"], len(result["details_critiques"]))
        self.assertEqual(result["violations_mineures"], len(result["details_mineures"]))

    def test_dashboard_uses_baseline_data_and_returns_staffing_counts(self):
        repository = DashboardMemoryRepository()

        result = dashboard(repository)

        self.assertEqual(result["employees"], len(defaults.EMPLOYES))
        self.assertEqual(result["pde"], sum(employee["qualifie"] for employee in defaults.EMPLOYES))
        self.assertEqual(repository.asserted_scope, "baseline")
        self.assertEqual(result["staffing"][0], {"jour": "lundi", "matin": 3, "apres_midi": 3})


class ToolBoundaryUnitTests(unittest.TestCase):
    def setUp(self):
        self.repository = MemoryRepository()
        self.repository.db = RecordingSession()

    def test_every_tool_schema_is_valid_and_has_a_registered_handler(self):
        names = [schema["function"]["name"] for schema in TOOLS_SCHEMA]

        self.assertEqual(len(names), len(set(names)))
        self.assertEqual(set(names), set(SERVICES))
        for schema in TOOLS_SCHEMA:
            with self.subTest(tool=schema["function"]["name"]):
                Draft202012Validator.check_schema(schema["function"]["parameters"])
                handler = "handle_" + schema["function"]["name"]
                self.assertTrue(callable(getattr(SERVICES[schema["function"]["name"]], handler, None)))

    def test_dispatch_executes_each_tool_against_synthetic_store(self):
        dispatcher = Dispatcher(self.repository, "manager")
        LeaveService(self.repository).handle_create_absence("Karim Benali", "2025-03-26", "Formation")
        calls = [
            ("get_planning", {}),
            ("modify_planning", {
                "employe": "Marie Leroy", "jour": "mercredi", "shift": "apres_midi", "action": "ajouter",
            }),
            ("generate_planning", {"remplacer_existant": False}),
            ("create_absence", {
                "employe": "Marie Leroy", "date": "2025-03-25", "type_absence": "Maladie",
            }),
            ("approve_absence", {"employe": "Marie Leroy", "date": "2025-03-25"}),
            ("reject_absence", {"employe": "Karim Benali", "date": "2025-03-26", "motif": "Synthetic reason"}),
            ("get_absences", {}),
            ("run_compliance_check", {}),
            ("save_planning_as_reference", {}),
            ("apply_reference_planning", {}),
            ("get_employee_schedule", {"employe": "Marie Leroy"}),
            ("get_notifications", {"employe": "Marie Leroy"}),
        ]

        results = [(name, dispatcher.execute(name, arguments)) for name, arguments in calls]

        self.assertEqual([name for name, _ in results], [schema["function"]["name"] for schema in TOOLS_SCHEMA])
        self.assertTrue(all(isinstance(result, dict) for _, result in results))
        by_name = dict(results)
        for name in (
            "modify_planning",
            "generate_planning",
            "create_absence",
            "approve_absence",
            "reject_absence",
            "save_planning_as_reference",
            "apply_reference_planning",
            "get_employee_schedule",
            "get_notifications",
        ):
            with self.subTest(tool=name):
                self.assertTrue(by_name[name]["succes"])
        self.assertIn("planning", by_name["get_planning"])
        self.assertIn("absences", by_name["get_absences"])
        self.assertIn("score_conformite", by_name["run_compliance_check"])
        self.assertEqual(len(self.repository.db.added), 6)
        rejection_audit = next(event for event in self.repository.db.added if event.action == "reject_absence")
        self.assertNotIn("motif", rejection_audit.details["arguments"])
        self.assertEqual(rejection_audit.actor["source"], "test")

    def test_employee_tool_list_and_execution_are_restricted_to_authenticated_identity(self):
        dispatcher = Dispatcher(self.repository, "employee", "Marie Leroy")

        self.assertEqual(
            {schema["function"]["name"] for schema in dispatcher.schemas},
            {"get_employee_schedule", "get_notifications", "create_absence", "list_shift_exchanges",
             "get_shift_exchange_options", "create_shift_exchange", "list_attendance",
             "get_attendance_timesheets", "get_attendance_exceptions", "get_attendance_corrections",
             "get_attendance_additional_hours"},
        )
        with self.assertRaises(AccessDenied):
            dispatcher.execute("get_planning", {})
        with self.assertRaises(AccessDenied):
            dispatcher.execute("get_employee_schedule", {"employe": "Karim Benali"})
        with self.assertRaises(AccessDenied):
            dispatcher.execute("create_absence", {
                "employe": "Karim Benali", "date": "2025-03-28", "type_absence": "Maladie",
            })

    def test_invalid_tool_arguments_are_rejected_before_service_execution(self):
        dispatcher = Dispatcher(self.repository, "manager")
        before = self.repository.load_store()

        invalid_arguments = [
            ("get_planning", {"jour": "lundi", "unexpected": True}),
            ("create_absence", {
                "employe": "Marie Leroy", "date": "2025-02-31", "type_absence": "Maladie",
            }),
            ("get_employee_schedule", {"employe": "M" * 1001}),
        ]
        for name, arguments in invalid_arguments:
            with self.subTest(tool=name, arguments=arguments):
                with self.assertRaises(InvalidArguments):
                    dispatcher.execute(name, arguments)

        self.assertEqual(self.repository.load_store(), before)
        self.assertEqual(self.repository.db.added, [])

    def test_json_boundary_serializes_tool_errors_without_executing_writes(self):
        dispatcher = Dispatcher(self.repository, "employee", "Marie Leroy")
        result = dispatcher.execute_json(
            "get_planning", {}
        )
        successful_result = dispatcher.execute_json(
            "get_employee_schedule", {"employe": "Marie Leroy"}
        )

        self.assertEqual(
            json.loads(result),
            {"succes": False, "erreur": "Accès limité à vos propres données"},
        )
        self.assertEqual(json.loads(successful_result)["employe"], "Marie Leroy")
        self.assertEqual(self.repository.db.added, [])


if __name__ == "__main__":
    unittest.main()
