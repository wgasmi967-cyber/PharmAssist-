from fastapi import APIRouter, Depends, HTTPException, Response
from app.core.auth import manager
from app.api.dependencies import repository
from app.reports.pdf import Reports
from app.services.dashboard import dashboard
from app.services.compliance import compliance_report
from app.schemas.requests import EmployeeResponse, DashboardResponse

router = APIRouter(tags=["management"], dependencies=[Depends(manager)])


@router.get("/dashboard", response_model=DashboardResponse)
def get_dashboard(repo=Depends(repository)):
    return dashboard(repo)


@router.get("/employees", response_model=list[EmployeeResponse])
def employees(repo=Depends(repository)):
    return repo.employees()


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
