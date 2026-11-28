"""Shared REST/agent boundary: authorization, validation, then original handlers."""
import json
from copy import deepcopy
from datetime import date
from jsonschema import Draft202012Validator, ValidationError
from app.agent.tool_schemas import ATTENDANCE_SCHEMA, EXCHANGE_SCHEMAS, TOOLS_SCHEMA
from app.services.planning import PlanningService
from app.services.leave import LeaveService
from app.services.employees import EmployeesService
from app.services.compliance import ComplianceService
from app.services.exchange import ExchangeError, ExchangeService
from app.services.attendance import AttendanceError, AttendanceService

EMPLOYEE_TOOLS = {"get_employee_schedule", "get_notifications", "create_absence"}
SERVICES = {
    **{n: PlanningService for n in ("get_planning", "modify_planning", "generate_planning", "save_planning_as_reference", "apply_reference_planning")},
    **{n: LeaveService for n in ("create_absence", "approve_absence", "reject_absence", "get_absences")},
    **{n: EmployeesService for n in ("get_employee_schedule", "get_notifications")},
    "run_compliance_check": ComplianceService,
}


class AccessDenied(Exception):
    pass


class InvalidArguments(Exception):
    pass


class Dispatcher:
    def __init__(self, repository, role, employee=None, employee_id=None):
        self.repository, self.role, self.employee = repository, role, employee
        self.employee_id = employee_id

    @property
    def schemas(self):
        schemas = [s for s in TOOLS_SCHEMA if self.role == "manager" or s["function"]["name"] in EMPLOYEE_TOOLS]
        return schemas + [ATTENDANCE_SCHEMA] + [schema for name, schema in EXCHANGE_SCHEMAS.items()
                          if name == "list_shift_exchanges" or self.role == "employee"]

    def execute(self, name, args):
        exchange = EXCHANGE_SCHEMAS.get(name)
        workforce_schema = ATTENDANCE_SCHEMA if name == "list_attendance" else exchange
        source = [workforce_schema] if workforce_schema else TOOLS_SCHEMA
        schema = next((s["function"]["parameters"] for s in source if s["function"]["name"] == name), None)
        if schema is None or not isinstance(args, dict):
            raise InvalidArguments("Outil ou arguments inconnus")
        if self.role != "manager" and not workforce_schema:
            if name not in EMPLOYEE_TOOLS or args.get("employe") != self.employee:
                raise AccessDenied("Accès limité à vos propres données")
        schema = deepcopy(schema)
        schema["additionalProperties"] = False
        try:
            Draft202012Validator(schema).validate(args)
            if "date" in args:
                date.fromisoformat(args["date"])
        except (ValidationError, ValueError, TypeError) as exc:
            raise InvalidArguments("Arguments invalides") from exc
        if any(isinstance(v, str) and len(v) > 1000 for v in args.values()):
            raise InvalidArguments("Argument trop long")
        if name == "list_attendance":
            return AttendanceService(self.repository, self.role, self.employee_id).list(include_history=False)
        if exchange:
            service = ExchangeService(self.repository, self.role, self.employee_id)
            command = {"list_shift_exchanges": service.list, "get_shift_exchange_options": service.options,
                       "create_shift_exchange": service.create}[name]
            return command(**args)
        result = getattr(SERVICES[name](self.repository), "handle_" + name)(**args)
        mutations = {"modify_planning", "generate_planning", "create_absence", "approve_absence",
                     "reject_absence", "save_planning_as_reference", "apply_reference_planning"}
        if name in mutations and not (name == "generate_planning" and not args["remplacer_existant"]):
            from app.services.audit import record
            record(self.repository.db, name, {
                "arguments": {k: v for k, v in args.items() if k != "motif"},
                "success": result.get("succes", False),
                "result": {k: result[k] for k in ("erreur", "remplacant", "solde_apres_deduction", "equipe", "jours_couverts") if k in result},
            })
        return result

    def execute_json(self, name, args):
        try:
            return json.dumps(self.execute(name, args), ensure_ascii=False)
        except (AccessDenied, InvalidArguments, ExchangeError, AttendanceError) as exc:
            return json.dumps({"succes": False, "erreur": str(exc)}, ensure_ascii=False)
