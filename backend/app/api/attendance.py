from fastapi import APIRouter, Depends, HTTPException

from app.api.dependencies import dispatcher
from app.schemas.requests import AttendanceCorrection, AttendanceEvent, AttendanceReason, AttendanceReport
from app.services.attendance import AttendanceError, AttendanceService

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


@router.post("/challenge")
def challenge(s=Depends(service)):
    return execute(s.challenge)


@router.post("/events")
def event(body: AttendanceEvent, s=Depends(service)):
    return execute(s.event, **body.model_dump())


@router.post("/reports")
def report(body: AttendanceReport, s=Depends(service)):
    return execute(s.report, **body.model_dump())


@router.post("/{record_id}/correct")
def correct(record_id: int, body: AttendanceCorrection, s=Depends(service)):
    return execute(s.correct, record_id, **body.model_dump())


@router.post("/{record_id}/validate")
def validate(record_id: int, s=Depends(service)):
    return execute(s.review, record_id)


@router.post("/{record_id}/reopen")
def reopen(record_id: int, body: AttendanceReason, s=Depends(service)):
    return execute(s.review, record_id, reopen=True, reason=body.reason)
