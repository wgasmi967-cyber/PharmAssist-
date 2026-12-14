"""Working-time decisions and monthly review over attendance projections."""

import hashlib
import json
from uuid import uuid4
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from pydantic import ValidationError

from app.models.entities import (AdditionalHoursDecision, Attendance, AttendanceActionProposal, AttendanceCorrectionProposal,
                                 AttendanceMonthClose, AttendanceMonthValidation, Employee)
from app.schemas.requests import (
    AttendanceAdditionalDecision, AttendanceCorrectionDecisionAction, AttendanceMissingOccurrenceCorrection,
    AttendanceMonthQuery, AttendanceMonthReopenAction, AttendanceMonthValidationAction,
    AttendancePreparedAction, AttendanceRecordCorrectionAction, AttendanceRecordValidationAction,
)
from app.services.attendance import AttendanceError
from app.services.attendance_projection import AttendanceProjection, LocalPeriod
from app.services.audit import record
from app.services.shift_occurrences import local_date, week_start


def ensure_unclosed_interval(service, start: datetime, end: datetime | None = None):
    """Keep ordinary attendance writes out of finalized local calendar months."""
    first = local_date(start).replace(day=1)
    last = local_date(end or start).replace(day=1)
    month = first
    while month <= last:
        closing = latest_close(service, month)
        if closing is not None and closing.reopened_at is None:
            raise AttendanceError(409, "Rouvrez le mois clôturé avant de modifier ses pointages.")
        month = (month.replace(day=28) + timedelta(days=4)).replace(day=1)


def day_source(service, employee_id: int, day: date) -> tuple[dict, str]:
    projection = AttendanceProjection(service, "day", day, employee_id)
    sheet = projection.timesheets(include_decisions=False)["employees"][0]
    period = LocalPeriod("day", day)
    rows = service.db.scalars(select(Attendance).where(
        Attendance.employee_id == employee_id).order_by(Attendance.id))
    evidence = [{
        "id": row.id, "start": row.clock_in_at.isoformat() if row.clock_in_at else None,
        "end": row.clock_out_at.isoformat() if row.clock_out_at else None,
        "planned_shift": row.planned_shift,
        "planned_start": row.planned_start.isoformat() if row.planned_start else None,
        "planned_end": row.planned_end.isoformat() if row.planned_end else None,
        "validated_at": row.validated_at.isoformat() if row.validated_at else None,
    } for row in rows if period.includes(row.day) or period.overlaps(row.clock_in_at, row.clock_out_at)]
    payload = {"sheet": sheet, "evidence": evidence,
               "absence": [a for a in service.approved_absence_rows()
                           if a["date"] == day.isoformat() and a["employe"] == projection.employees[employee_id]],
               "planning": service.repo.planning("current") if week_start(day) == week_start(local_date(projection.instant)) else None}
    source_hash = hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()
    return sheet, source_hash


def additional_hours_view(service, decision):
    _, source_hash = day_source(service, decision.employee_id, decision.day)
    return {
        "id": decision.id, "employee_id": decision.employee_id, "day": decision.day,
        "eligible_seconds": decision.eligible_seconds, "approved_seconds": decision.approved_seconds,
        "reason": decision.reason, "reviewer_id": decision.reviewer_id,
        "created_at": decision.created_at, "superseded_at": decision.superseded_at,
        "current": decision.superseded_at is None and source_hash == decision.source_hash,
        "overtime_classification": "requires_policy_review",
    }


def decide_additional_hours(service, employee_id: int, day: date, approved_seconds: int, reason: str):
    service.repo.lock()
    service.require_manager()
    ensure_unclosed_interval(service, LocalPeriod("day", day).start)
    if not reason.strip():
        raise AttendanceError(422, "Motif requis.")
    if service.db.get(Employee, employee_id) is None:
        raise AttendanceError(404, "Employé introuvable.")
    if day > local_date(datetime.now(timezone.utc)):
        raise AttendanceError(422, "Choisissez une date de travail écoulée.")
    sheet, source_hash = day_source(service, employee_id, day)
    eligible = sheet["positive_difference_seconds"]
    if not eligible or sheet["open_count"] or sheet["incomplete_count"] or sheet["pending_count"]:
        raise AttendanceError(409, "La durée supplémentaire doit être établie avant décision.")
    if not 0 <= approved_seconds <= eligible:
        raise AttendanceError(422, "Durée approuvée supérieure à la durée supplémentaire établie.")
    active = service.db.scalar(select(AdditionalHoursDecision).where(
        AdditionalHoursDecision.employee_id == employee_id, AdditionalHoursDecision.day == day,
        AdditionalHoursDecision.superseded_at.is_(None)).with_for_update())
    if active and active.source_hash == source_hash and active.approved_seconds == approved_seconds:
        return {"succes": True, "decision": additional_hours_view(service, active)}
    instant = datetime.now(timezone.utc)
    if active:
        active.superseded_at = instant
        service.db.flush()
    decision = AdditionalHoursDecision(employee_id=employee_id, day=day, eligible_seconds=eligible,
        approved_seconds=approved_seconds, source_hash=source_hash, reason=reason.strip(),
        reviewer_id=service.db.info["actor"]["id"], created_at=instant)
    service.db.add(decision)
    service.db.flush()
    record(service.db, "attendance_additional_hours_decided", {
        "decision_id": decision.id, "employee_id": employee_id, "day": day.isoformat(),
        "eligible_seconds": eligible, "approved_seconds": approved_seconds, "reason": reason.strip(),
        "supersedes": active.id if active else None,
    })
    return {"succes": True, "decision": additional_hours_view(service, decision)}


def list_additional_hours(service, employee_id=None):
    if service.role != "manager":
        service.require_employee()
        if employee_id not in (None, service.employee_id):
            raise AttendanceError(403, "Accès réservé à vos pointages.")
        employee_id = service.employee_id
    query = select(AdditionalHoursDecision).order_by(AdditionalHoursDecision.day.desc(), AdditionalHoursDecision.id.desc())
    if employee_id is not None:
        query = query.where(AdditionalHoursDecision.employee_id == employee_id)
    return {"decisions": [additional_hours_view(service, row) for row in service.db.scalars(query)]}


def month_period(service, month):
    if month.day != 1:
        raise AttendanceError(422, "Indiquez le premier jour du mois.")
    period = LocalPeriod("month", month)
    if period.end > datetime.now(timezone.utc):
        raise AttendanceError(409, "Le mois est encore ouvert.")
    return period


def latest_close(service, month):
    return service.db.scalar(select(AttendanceMonthClose).where(AttendanceMonthClose.month == month)
        .order_by(AttendanceMonthClose.version.desc()).limit(1))


def require_open_month(service, month):
    period = month_period(service, month)
    ensure_not_closed_month(service, month)
    return period


def ensure_not_closed_month(service, month):
    if month.day != 1:
        raise AttendanceError(422, "Indiquez le premier jour du mois.")
    closing = latest_close(service, month)
    if closing is not None and closing.reopened_at is None:
        raise AttendanceError(409, "Rouvrez ce mois avant une nouvelle décision.")


def month_employee_state(service, month, employee_id):
    period = LocalPeriod("month", month)
    projection = AttendanceProjection(service, "month", month, employee_id)
    sheet = projection.timesheets()["employees"][0]
    exceptions = projection.exceptions()["exceptions"]
    proposals = list(service.db.scalars(select(AttendanceCorrectionProposal).where(
        AttendanceCorrectionProposal.employee_id == employee_id,
        AttendanceCorrectionProposal.status == "pending",
        AttendanceCorrectionProposal.day >= month,
        AttendanceCorrectionProposal.day < period.next_day,
    ).order_by(AttendanceCorrectionProposal.id)))
    unresolved = ["attendance_incomplete"] if sheet["open_count"] or sheet["incomplete_count"] else []
    if proposals:
        unresolved.append("correction_pending")
    if any(row.clock_out_at and not row.validated_at for row in projection.records):
        unresolved.append("attendance_unvalidated")
    if any(item["attendance_id"] is None for item in exceptions):
        unresolved.append("expected_shift_missing")
    day = month
    while day < period.next_day:
        day_sheet, _ = day_source(service, employee_id, day)
        positive = day_sheet["positive_difference_seconds"]
        if positive:
            decision = service.db.scalar(select(AdditionalHoursDecision).where(
                AdditionalHoursDecision.employee_id == employee_id, AdditionalHoursDecision.day == day,
                AdditionalHoursDecision.superseded_at.is_(None)))
            if decision is None or not additional_hours_view(service, decision)["current"]:
                unresolved.append("additional_hours_undecided")
                break
        day += timedelta(days=1)
    evidence = [{"id": row.id, "start": row.clock_in_at, "end": row.clock_out_at,
                 "validated_at": row.validated_at, "planned_shift": row.planned_shift,
                 "planned_start": row.planned_start, "planned_end": row.planned_end}
                for row in projection.records]
    payload = {"sheet": sheet, "evidence": evidence, "exceptions": exceptions,
               "pending_proposals": [p.id for p in proposals]}
    source_hash = hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()
    validation = service.db.scalar(select(AttendanceMonthValidation).where(
        AttendanceMonthValidation.employee_id == employee_id, AttendanceMonthValidation.month == month))
    return {"timesheet": sheet, "issues": sorted(set(unresolved)), "source_hash": source_hash,
            "validated": validation is not None and validation.source_hash == source_hash,
            "attendance_ids": sorted(row.id for row in projection.records)}


def month_status(service, month):
    service.require_manager()
    if month.day != 1:
        raise AttendanceError(422, "Indiquez le premier jour du mois.")
    employees = service.db.scalars(select(Employee.id).order_by(Employee.id))
    items = [{"employee_id": employee_id, **month_employee_state(service, month, employee_id)}
             for employee_id in employees]
    closing = latest_close(service, month)
    return {"month": month, "employees": items,
            "closing": {"version": closing.version, "closed_at": closing.closed_at,
                        "reopened_at": closing.reopened_at} if closing else None}


def validate_normal(service, month):
    service.repo.lock()
    service.require_manager()
    ensure_not_closed_month(service, month)
    projection = AttendanceProjection(service, "month", month, None)
    flagged = {item["attendance_id"] for item in projection.exceptions()["exceptions"]}
    ids = []
    for row in projection.records:
        if row.id not in flagged and row.clock_out_at and not row.validated_at:
            service.review(row.id)
            ids.append(row.id)
    return {"succes": True, "validated_ids": ids}


def validate_month(service, month, employee_ids):
    service.repo.lock()
    service.require_manager()
    require_open_month(service, month)
    if not employee_ids or len(employee_ids) != len(set(employee_ids)):
        raise AttendanceError(422, "Sélectionnez des employés distincts.")
    result = []
    for employee_id in employee_ids:
        if service.db.get(Employee, employee_id) is None:
            raise AttendanceError(404, "Employé introuvable.")
        state = month_employee_state(service, month, employee_id)
        if state["issues"]:
            raise AttendanceError(409, f"Révisions requises pour employé {employee_id}: {', '.join(state['issues'])}.")
        validation = service.db.scalar(select(AttendanceMonthValidation).where(
            AttendanceMonthValidation.employee_id == employee_id,
            AttendanceMonthValidation.month == month).with_for_update())
        if validation is None:
            validation = AttendanceMonthValidation(employee_id=employee_id, month=month)
            service.db.add(validation)
        validation.source_hash = state["source_hash"]
        validation.validated_at = datetime.now(timezone.utc)
        validation.validator_id = service.db.info["actor"]["id"]
        result.append(employee_id)
    record(service.db, "attendance_month_validated", {"month": month.isoformat(), "employee_ids": result})
    return {"succes": True, "employee_ids": result}


def close_month(service, month):
    service.repo.lock()
    service.require_manager()
    period = month_period(service, month)
    previous = latest_close(service, month)
    if previous is not None and previous.reopened_at is None:
        return {"succes": True, "version": previous.version, "snapshot": previous.snapshot}
    status = month_status(service, month)
    if any(item["issues"] or not item["validated"] for item in status["employees"]):
        raise AttendanceError(409, "Validez tous les relevés et résolvez les révisions avant clôture.")
    employees = []
    for item in status["employees"]:
        validation = service.db.scalar(select(AttendanceMonthValidation).where(
            AttendanceMonthValidation.employee_id == item["employee_id"],
            AttendanceMonthValidation.month == month))
        sessions = []
        for attendance_id in item["attendance_ids"]:
            row = service.db.get(Attendance, attendance_id)
            sessions.append({"id": row.id, "day": row.day, "planned_shift": row.planned_shift,
                "planned_start": row.planned_start, "planned_end": row.planned_end,
                "clock_in_at": row.clock_in_at, "clock_out_at": row.clock_out_at,
                "original_clock_in_at": row.original_clock_in_at,
                "original_clock_out_at": row.original_clock_out_at,
                "validated_at": row.validated_at, "validator_id": row.validator_id})
        employees.append({"employee_id": item["employee_id"], "timesheet": item["timesheet"],
                          "sessions": sessions, "source_hash": item["source_hash"],
                          "validated_at": validation.validated_at,
                          "validator_id": validation.validator_id})
    snapshot = {"month": month.isoformat(), "period_end": period.next_day.isoformat(), "employees": employees}
    snapshot = json.loads(json.dumps(snapshot, default=str))
    version = previous.version + 1 if previous else 1
    closing = AttendanceMonthClose(month=month, version=version, snapshot=snapshot,
        closed_at=datetime.now(timezone.utc), closer_id=service.db.info["actor"]["id"])
    service.db.add(closing)
    service.db.flush()
    record(service.db, "attendance_month_closed", {"month": month.isoformat(), "version": version})
    return {"succes": True, "version": version, "snapshot": snapshot}


def reopen_month(service, month, reason):
    service.repo.lock()
    service.require_manager()
    if not reason.strip():
        raise AttendanceError(422, "Motif requis.")
    closing = latest_close(service, month)
    if closing is None or closing.reopened_at is not None:
        raise AttendanceError(409, "Aucune clôture active à rouvrir.")
    closing.reopened_at = datetime.now(timezone.utc)
    closing.reopener_id = service.db.info["actor"]["id"]
    closing.reopen_reason = reason.strip()
    for validation in service.db.scalars(select(AttendanceMonthValidation).where(
            AttendanceMonthValidation.month == month)):
        service.db.delete(validation)
    record(service.db, "attendance_month_reopened", {
        "month": month.isoformat(), "version": closing.version, "reason": reason.strip()})
    return {"succes": True, "version": closing.version}


def finalized_attendance(service, month, version=None, employee_id=None):
    if service.role != "manager":
        service.require_employee()
        if employee_id not in (None, service.employee_id):
            raise AttendanceError(403, "Accès réservé à vos pointages.")
        employee_id = service.employee_id
    query = select(AttendanceMonthClose).where(AttendanceMonthClose.month == month)
    if version is not None:
        query = query.where(AttendanceMonthClose.version == version)
    closing = service.db.scalar(query.order_by(AttendanceMonthClose.version.desc()).limit(1))
    if closing is None:
        raise AttendanceError(404, "Clôture introuvable.")
    rows = closing.snapshot["employees"]
    if employee_id is not None:
        rows = [row for row in rows if row["employee_id"] == employee_id]
    return {"month": month, "version": closing.version, "closed_at": closing.closed_at,
            "reopened_at": closing.reopened_at, "employees": rows}


ACTION_MODELS = {
    "correct_record": AttendanceRecordCorrectionAction,
    "correct_missing": AttendanceMissingOccurrenceCorrection,
    "validate_records": AttendanceRecordValidationAction,
    "validate_normal": AttendanceMonthQuery,
    "decide_correction": AttendanceCorrectionDecisionAction,
    "decide_additional_hours": AttendanceAdditionalDecision,
    "validate_month": AttendanceMonthValidationAction,
    "close_month": AttendanceMonthQuery,
    "reopen_month": AttendanceMonthReopenAction,
}


def action_source(service, operation, args):
    """Validate a proposed operation and capture every relevant source revision."""
    service.require_manager()
    if operation == "correct_record":
        row = service.get(args["record_id"])
        if row.validated_at:
            raise AttendanceError(409, "Rouvrez le pointage validé avant de le corriger.")
        service.validate_correction(row, args["clock_in_at"], args["clock_out_at"], datetime.now(timezone.utc))
        return {"record": service.correction_target_snapshot(row),
                "day": day_source(service, row.employee_id, row.day)[1]}
    if operation == "correct_missing":
        row = service.missing_occurrence(args["employee_id"], args["day"], args["planned_shift"],
                                         datetime.now(timezone.utc))
        service.validate_correction(row, args["clock_in_at"], args["clock_out_at"], datetime.now(timezone.utc))
        return service.correction_target_snapshot(row)
    if operation == "validate_records":
        ids = args["record_ids"]
        if len(set(ids)) != len(ids) or any(not isinstance(row_id, int) or row_id <= 0 for row_id in ids):
            raise AttendanceError(422, "Sélectionnez des pointages distincts.")
        rows = [service.get(row_id) for row_id in ids]
        for row in rows:
            if not row.clock_out_at or row.validated_at:
                raise AttendanceError(409, "Un pointage ne peut pas être validé dans cet état.")
            service.require_open_interval(row.clock_in_at or row.planned_start, row.clock_out_at)
        return [{"record": service.correction_target_snapshot(row),
                 "day": day_source(service, row.employee_id, row.day)[1]} for row in rows]
    if operation == "decide_correction":
        proposal = service.db.get(AttendanceCorrectionProposal, args["proposal_id"])
        if proposal is None or proposal.status != "pending":
            raise AttendanceError(409, "Demande de correction indisponible.")
        target = None
        if args["approve"]:
            row = service.proposal_target(proposal, datetime.now(timezone.utc))
            service.validate_correction(row, proposal.clock_in_at, proposal.clock_out_at, datetime.now(timezone.utc))
            target = service.correction_target_snapshot(row)
        return {"id": proposal.id, "status": proposal.status, "target": target,
                "proposed": {"start": proposal.clock_in_at, "end": proposal.clock_out_at}}
    if operation == "decide_additional_hours":
        ensure_unclosed_interval(service, LocalPeriod("day", args["day"]).start)
        sheet, source_hash = day_source(service, args["employee_id"], args["day"])
        eligible = sheet["positive_difference_seconds"]
        if not eligible or sheet["open_count"] or sheet["incomplete_count"] or sheet["pending_count"]:
            raise AttendanceError(409, "Durée supplémentaire non établie.")
        if not 0 <= args["approved_seconds"] <= eligible:
            raise AttendanceError(422, "Durée approuvée invalide.")
        active = service.db.scalar(select(AdditionalHoursDecision).where(
            AdditionalHoursDecision.employee_id == args["employee_id"],
            AdditionalHoursDecision.day == args["day"],
            AdditionalHoursDecision.superseded_at.is_(None)))
        return {"source_hash": source_hash, "eligible_seconds": eligible,
                "active_decision": active.id if active else None}
    month = args["month"]
    if operation == "reopen_month":
        closing = latest_close(service, month)
        if closing is None or closing.reopened_at is not None:
            raise AttendanceError(409, "Aucune clôture active à rouvrir.")
        return {"version": closing.version, "closed_at": closing.closed_at}
    if operation == "validate_normal":
        ensure_not_closed_month(service, month)
    else:
        require_open_month(service, month)
    status = month_status(service, month)
    if operation == "validate_month":
        ids = args["employee_ids"]
        if len(set(ids)) != len(ids) or any(not isinstance(employee_id, int) or employee_id <= 0
                                            for employee_id in ids):
            raise AttendanceError(422, "Sélection invalide.")
        if set(ids) - {item["employee_id"] for item in status["employees"]}:
            raise AttendanceError(404, "Employé introuvable.")
        return [item for item in status["employees"] if item["employee_id"] in ids]
    return status


def action_digest(source):
    return hashlib.sha256(json.dumps(source, sort_keys=True, default=str).encode()).hexdigest()


def action_view(row):
    return {"id": row.id, "operation": row.operation, "arguments": row.arguments,
            "expires_at": row.expires_at, "created_at": row.created_at,
            "executed_at": row.executed_at, "result": row.result}


def prepare_action(service, operation, arguments):
    service.repo.lock()
    service.require_manager()
    try:
        payload = ACTION_MODELS[operation].model_validate(arguments)
    except (KeyError, ValidationError, TypeError) as exc:
        raise AttendanceError(422, "Opération ou arguments invalides.") from exc
    args = payload.model_dump()
    source = action_source(service, operation, args)
    instant = datetime.now(timezone.utc)
    row = AttendanceActionProposal(id=str(uuid4()), user_id=service.db.info["actor"]["id"],
        operation=operation, arguments=payload.model_dump(mode="json"), source_hash=action_digest(source),
        created_at=instant, expires_at=instant + timedelta(minutes=10))
    service.db.add(row)
    service.db.flush()
    record(service.db, "attendance_action_prepared", {"id": row.id, "operation": operation,
        "arguments": row.arguments})
    return {"succes": True, "action": action_view(row)}


def list_prepared_actions(service):
    service.require_manager()
    rows = service.db.scalars(select(AttendanceActionProposal).where(
        AttendanceActionProposal.user_id == service.db.info["actor"]["id"],
        AttendanceActionProposal.executed_at.is_(None),
        AttendanceActionProposal.expires_at > datetime.now(timezone.utc),
    ).order_by(AttendanceActionProposal.created_at.desc()).limit(50))
    return {"actions": [action_view(row) for row in rows]}


def confirm_action(service, action_id):
    service.repo.lock()
    service.require_manager()
    row = service.db.scalar(select(AttendanceActionProposal).where(
        AttendanceActionProposal.id == action_id).with_for_update())
    if row is None or row.user_id != service.db.info["actor"]["id"]:
        raise AttendanceError(404, "Action préparée introuvable.")
    if row.executed_at is not None or row.expires_at <= datetime.now(timezone.utc):
        raise AttendanceError(409, "Action déjà exécutée ou expirée.")
    args = ACTION_MODELS[row.operation].model_validate(row.arguments).model_dump()
    if action_digest(action_source(service, row.operation, args)) != row.source_hash:
        raise AttendanceError(409, "Les données ont changé. Préparez une nouvelle action.")
    if row.operation == "correct_record":
        result = service.correct(args.pop("record_id"), **args)
    elif row.operation == "correct_missing":
        args.pop("kind", None)
        result = service.correct_missing_occurrence(**args)
    elif row.operation == "validate_records":
        result = {"succes": True, "validated_ids": [service.review(record_id)["attendance"]["id"]
                                                 for record_id in args["record_ids"]]}
    elif row.operation == "validate_normal":
        result = validate_normal(service, args["month"])
    elif row.operation == "decide_correction":
        result = service.decide_correction(args["proposal_id"], approve=args["approve"], reason=args["reason"])
    elif row.operation == "decide_additional_hours":
        result = decide_additional_hours(service, **args)
    elif row.operation == "validate_month":
        result = validate_month(service, **args)
    elif row.operation == "close_month":
        result = close_month(service, args["month"])
    else:
        result = reopen_month(service, **args)
    row.executed_at = datetime.now(timezone.utc)
    row.result = json.loads(json.dumps(result, default=str))
    record(service.db, "attendance_action_confirmed", {"id": row.id, "operation": row.operation})
    return {"succes": True, "action": action_view(row)}
