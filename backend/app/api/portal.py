from fastapi import APIRouter, Depends, HTTPException
from app.api.dependencies import dispatcher, run

router = APIRouter(tags=["employee portal"])


def employee_dispatcher(d=Depends(dispatcher)):
    if not d.employee:
        raise HTTPException(403, "Compte employé requis")
    return d


@router.get("/portal")
def portal(d=Depends(employee_dispatcher)) -> dict:
    return run(d, "get_employee_schedule", {"employe": d.employee})


@router.get("/notifications")
def notifications(d=Depends(employee_dispatcher)) -> dict:
    return run(d, "get_notifications", {"employe": d.employee})


@router.post("/notifications/read")
def read_notifications(d=Depends(employee_dispatcher)) -> dict:
    d.repository.mark_notifications_read(d.employee)
    return {"succes": True}
