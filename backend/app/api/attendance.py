from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.dependencies import dispatcher
from app.schemas.attendance import AttendanceExceptionsResponse, AttendancePeriod, TimesheetsResponse
from app.schemas.requests import (
    AttendanceCorrection, AttendanceEvent, AttendanceManualRegistration, AttendanceMissingOccurrenceCorrection,
    AttendanceProposal, AttendanceReason, AttendanceReport, AttendanceAdditionalDecision,
    AttendanceMonthValidationRequest,
    AttendancePreparedAction,
)
from app.services.attendance import AttendanceError, AttendanceService
from app.services.attendance_projection import AttendanceProjection
from app.services.attendance_management import (
    close_month, decide_additional_hours, finalized_attendance, list_additional_hours,
    month_status, reopen_month, validate_month, validate_normal, prepare_action,
    list_prepared_actions, confirm_action,
)

router = APIRouter(prefix="/attendance", tags=["attendance"])


def service(d=Depends(dispatcher)):
    return AttendanceService(d.repository, d.role, d.employee_id)


def execute(command, *args, **kwargs):
    try:
        return command(*args, **kwargs)
    except AttendanceError as exc:
        raise HTTPException(exc.status, str(exc)) from exc


@router.get("")
def list_attendance(s=Depends(service)):
    return execute(s.list)


def projection(period: AttendancePeriod = "day", day: date | None = Query(None, alias="date"),
               employee_id: int | None = Query(None, gt=0), s=Depends(service)):
    return execute(AttendanceProjection, s, period, day, employee_id)


@router.get("/timesheets", response_model=TimesheetsResponse)
def timesheets(p=Depends(projection)):
    return p.timesheets()


@router.get("/exceptions", response_model=AttendanceExceptionsResponse)
def exceptions(p=Depends(projection)):
    return p.exceptions()


@router.get("/additional-hours")
def additional_hours(employee_id: int | None = Query(None, gt=0), s=Depends(service)):
    return execute(list_additional_hours, s, employee_id)


@router.get("/actions")
def prepared_actions(s=Depends(service)):
    return execute(list_prepared_actions, s)


@router.post("/actions")
def prepare_attendance_action(body: AttendancePreparedAction, s=Depends(service)):
    return execute(prepare_action, s, **body.model_dump())


@router.post("/actions/{action_id}/confirm")
def confirm_attendance_action(action_id: str, s=Depends(service)):
    return execute(confirm_action, s, action_id)


@router.post("/additional-hours")
def decide_hours(body: AttendanceAdditionalDecision, s=Depends(service)):
    return execute(decide_additional_hours, s, **body.model_dump())


@router.get("/months/{month}")
def monthly_status(month: date, s=Depends(service)):
    return execute(month_status, s, month)


@router.post("/months/{month}/validate-normal")
def monthly_validate_normal(month: date, s=Depends(service)):
    return execute(validate_normal, s, month)


@router.post("/months/{month}/validate")
def monthly_validate(month: date, body: AttendanceMonthValidationRequest, s=Depends(service)):
    return execute(validate_month, s, month, body.employee_ids)


@router.post("/months/{month}/close")
def monthly_close(month: date, s=Depends(service)):
    return execute(close_month, s, month)


@router.post("/months/{month}/reopen")
def monthly_reopen(month: date, body: AttendanceReason, s=Depends(service)):
    return execute(reopen_month, s, month, body.reason)


@router.get("/months/{month}/finalized")
def monthly_finalized(month: date, version: int | None = Query(None, gt=0),
                      employee_id: int | None = Query(None, gt=0), s=Depends(service)):
    return execute(finalized_attendance, s, month, version, employee_id)


@router.post("/challenge")
def challenge(s=Depends(service)):
    return execute(s.challenge)


@router.post("/events")
def event(body: AttendanceEvent, s=Depends(service)):
    return execute(s.event, **body.model_dump())


@router.post("/reports")
def report(body: AttendanceReport, s=Depends(service)):
    return execute(s.report, **body.model_dump())


@router.post("/manual")
def register_manual(body: AttendanceManualRegistration, s=Depends(service)):
    return execute(s.register_manual, **body.model_dump())


@router.get("/correction-proposals")
def pending_correction_proposals(s=Depends(service)):
    return execute(s.pending_corrections)


@router.get("/correction-requests")
def correction_requests(employee_id: int | None = Query(None, gt=0), s=Depends(service)):
    return execute(s.correction_requests, employee_id)


@router.post("/correction-proposals")
def propose_correction(body: AttendanceProposal, s=Depends(service)):
    return execute(s.propose_correction, **body.model_dump())


@router.post("/correction-proposals/{proposal_id}/approve")
def approve_correction(proposal_id: int, body: AttendanceReason, s=Depends(service)):
    return execute(s.decide_correction, proposal_id, approve=True, reason=body.reason)


@router.post("/correction-proposals/{proposal_id}/reject")
def reject_correction(proposal_id: int, body: AttendanceReason, s=Depends(service)):
    return execute(s.decide_correction, proposal_id, approve=False, reason=body.reason)


@router.post("/corrections")
def correct_missing_occurrence(body: AttendanceMissingOccurrenceCorrection, s=Depends(service)):
    return execute(s.correct_missing_occurrence, **body.model_dump(exclude={"kind"}))


@router.post("/{record_id}/correct")
def correct(record_id: int, body: AttendanceCorrection, s=Depends(service)):
    return execute(s.correct, record_id, **body.model_dump())


@router.post("/{record_id}/validate")
def validate(record_id: int, s=Depends(service)):
    return execute(s.review, record_id)


@router.post("/{record_id}/reopen")
def reopen(record_id: int, body: AttendanceReason, s=Depends(service)):
    return execute(s.review, record_id, reopen=True, reason=body.reason)
