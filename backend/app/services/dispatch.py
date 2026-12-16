"""Shared REST/agent boundary: authorization, validation, then original handlers."""
import json
from copy import deepcopy
from datetime import date
from jsonschema import Draft202012Validator, ValidationError
from app.agent.tool_schemas import ATTENDANCE_SCHEMAS, EXCHANGE_SCHEMAS, TOOLS_SCHEMA
from app.services.planning import PlanningService
from app.services.leave import LeaveService
from app.services.employees import EmployeesService
from app.services.compliance import ComplianceService
from app.services.exchange import ExchangeError, ExchangeService
from app.services.attendance import AttendanceError, AttendanceService
from app.services.attendance_projection import AttendanceProjection
from app.services.attendance_management import (
    list_additional_hours, month_status, prepare_action,
)

EMPLOYEE_TOOLS = {"get_employee_schedule", "get_notifications", "create_absence"}
CHAT_CONFIRMATION_TOOLS = {"modify_planning", "create_absence", "approve_absence", "reject_absence",
                           "save_planning_as_reference", "apply_reference_planning"}


def needs_chat_confirmation(name, args):
    return name in CHAT_CONFIRMATION_TOOLS or (name == "generate_planning" and args.get("remplacer_existant") is True)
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
        schemas += [schema for name, schema in ATTENDANCE_SCHEMAS.items()
                    if self.role == "manager" or name not in {"get_attendance_month_status", "prepare_attendance_action"}]
        return schemas + [schema for name, schema in EXCHANGE_SCHEMAS.items()
                          if name == "list_shift_exchanges" or self.role == "employee"]

    def validate(self, name, args):
        exchange = EXCHANGE_SCHEMAS.get(name)
        workforce_schema = ATTENDANCE_SCHEMAS.get(name) or exchange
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
            for key in ("date", "day", "month"):
                if key in args and args[key] is not None:
                    date.fromisoformat(args[key])
        except (ValidationError, ValueError, TypeError) as exc:
            raise InvalidArguments("Arguments invalides") from exc
        if any(isinstance(v, str) and len(v) > 1000 for v in args.values()):
            raise InvalidArguments("Argument trop long")
        return exchange

    def execute(self, name, args):
        exchange = self.validate(name, args)
        if needs_chat_confirmation(name, args) and getattr(self.repository, "db", None) is not None:
            if self.repository.db.info.get("actor", {}).get("source") == "agent":
                raise AccessDenied("Confirmez cette action avant exécution")
        if name in ATTENDANCE_SCHEMAS:
            service = AttendanceService(self.repository, self.role, self.employee_id)
            if name == "list_attendance":
                return service.list(include_history=False)
            if name in {"get_attendance_timesheets", "get_attendance_exceptions"}:
                projection = AttendanceProjection(service, args.get("period", "week"),
                    date.fromisoformat(args["day"]) if args.get("day") else None, args.get("employee_id"))
                return projection.timesheets() if name == "get_attendance_timesheets" else projection.exceptions()
            if name == "get_attendance_corrections":
                return service.correction_requests(args.get("employee_id"))
            if name == "get_attendance_additional_hours":
                return list_additional_hours(service, args.get("employee_id"))
            if name == "get_attendance_month_status":
                return month_status(service, date.fromisoformat(args["month"]))
            return prepare_action(service, args["operation"], args["arguments"])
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
            return json.dumps(self.execute(name, args), ensure_ascii=False, default=str)
        except (AccessDenied, InvalidArguments, ExchangeError, AttendanceError) as exc:
            return json.dumps({"succes": False, "erreur": str(exc)}, ensure_ascii=False)

    def prepare_chat_json(self, name, args):
        from app.services.chat_actions import prepare
        try:
            return json.dumps(prepare(self, name, args), ensure_ascii=False, default=str)
        except (AccessDenied, InvalidArguments) as exc:
            return json.dumps({"succes": False, "erreur": str(exc)}, ensure_ascii=False)
