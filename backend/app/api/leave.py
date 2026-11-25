from fastapi import APIRouter, Depends
from app.core.auth import manager
from app.api.dependencies import dispatcher, run
from app.schemas.requests import AbsenceKey, CreateAbsence, RejectAbsence

router = APIRouter(prefix="/absences", tags=["leave"])


@router.get("")
def absences(d=Depends(dispatcher)) -> dict:
    if d.role == "employee":
        values = run(d, "get_employee_schedule", {"employe": d.employee})["mes_absences"]
        return {"absences": values, "total": len(values)}
    return run(d, "get_absences")


@router.post("")
def create_absence(body: CreateAbsence, d=Depends(dispatcher)) -> dict:
    return run(d, "create_absence", body.model_dump(mode="json"))


@router.post("/approve", dependencies=[Depends(manager)])
def approve(body: AbsenceKey, d=Depends(dispatcher)) -> dict:
    return run(d, "approve_absence", body.model_dump(mode="json"))


@router.post("/reject", dependencies=[Depends(manager)])
def reject(body: RejectAbsence, d=Depends(dispatcher)) -> dict:
    return run(d, "reject_absence", body.model_dump(mode="json"))
