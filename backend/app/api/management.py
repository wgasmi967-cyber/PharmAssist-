from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from app.core.auth import manager
from app.api.dependencies import repository
from app.db.session import get_db
from app.models.entities import Employee, EmployeePhoto
from app.reports.pdf import Reports
from app.services.dashboard import dashboard
from app.services.compliance import compliance_report
from app.services.audit import record
from app.services.employee_photos import normalize_photo, read_upload
from app.schemas.requests import EmployeeResponse, DashboardResponse

router = APIRouter(tags=["management"], dependencies=[Depends(manager)])


@router.get("/dashboard", response_model=DashboardResponse)
def get_dashboard(repo=Depends(repository)):
    return dashboard(repo)


@router.get("/employees", response_model=list[EmployeeResponse])
def employees(repo=Depends(repository)):
    photos = set(repo.db.scalars(select(EmployeePhoto.employee_id)))
    return [{**employee, "has_photo": employee["id"] in photos} for employee in repo.employees()]


@router.get("/employees/{employee_id}/photo")
def employee_photo(employee_id: int, db=Depends(get_db, scope="function")):
    photo = db.get(EmployeePhoto, employee_id)
    if photo is None:
        raise HTTPException(404, "Photo introuvable.")
    return Response(photo.image, media_type="image/jpeg")


def lock_employee_for_photo(db, employee_id, user):
    if db.get(Employee, employee_id, with_for_update=True) is None:
        raise HTTPException(404, "Employé introuvable.")
    db.info["actor"] = {"id": user.id, "username": user.username, "role": user.role, "source": "rest"}


@router.put("/employees/{employee_id}/photo")
def update_employee_photo(employee_id: int, upload=Depends(read_upload),
                          db=Depends(get_db, scope="function"), user=Depends(manager)):
    image = normalize_photo(*upload)
    lock_employee_for_photo(db, employee_id, user)
    photo = db.get(EmployeePhoto, employee_id)
    if photo is None:
        db.add(EmployeePhoto(employee_id=employee_id, image=image))
    else:
        photo.image = image
    record(db, "employee_photo_updated", {"employee_id": employee_id})
    return {"succes": True}


@router.delete("/employees/{employee_id}/photo")
def remove_employee_photo(employee_id: int, db=Depends(get_db, scope="function"), user=Depends(manager)):
    lock_employee_for_photo(db, employee_id, user)
    photo = db.get(EmployeePhoto, employee_id)
    if photo is not None:
        db.delete(photo)
        record(db, "employee_photo_removed", {"employee_id": employee_id})
    return {"succes": True}


@router.get("/compliance")
def compliance(repo=Depends(repository)) -> dict:
    return compliance_report(repo)


@router.get("/alerts")
def alerts(repo=Depends(repository)) -> dict:
    meta = repo.metadata()
    return {"alerts": meta["alerts"], "forecast": meta["forecast"]}


@router.get("/history")
def history(repo=Depends(repository)) -> list[dict]:
    return repo.load_store()["historique_actions"]


@router.get("/team/recent-absences")
def recent_absences(repo=Depends(repository)) -> list[dict]:
    return repo.absences("baseline")


@router.post("/reset")
def reset(repo=Depends(repository)) -> dict:
    repo.reset_store()
    return {"succes": True}


@router.get("/reports/{kind}.pdf")
def report(kind: str, repo=Depends(repository)):
    if kind not in {"planning", "conformite"}:
        raise HTTPException(404, "Rapport inconnu")
    data = getattr(Reports(repo), f"export_{kind}_pdf")()
    return Response(data, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{kind}.pdf"'})
