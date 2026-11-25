from fastapi import APIRouter, Depends
from app.core.auth import manager
from app.api.dependencies import dispatcher, run
from app.schemas.requests import ModifyPlanning, GeneratePlanning

router = APIRouter(prefix="/planning", tags=["planning"], dependencies=[Depends(manager)])


@router.get("")
def planning(d=Depends(dispatcher)) -> dict:
    return run(d, "get_planning")


@router.post("/modify")
def modify(body: ModifyPlanning, d=Depends(dispatcher)) -> dict:
    return run(d, "modify_planning", body.model_dump())


@router.post("/generate")
def generate(body: GeneratePlanning, d=Depends(dispatcher)) -> dict:
    return run(d, "generate_planning", body.model_dump())


@router.post("/reference")
def save_reference(d=Depends(dispatcher)) -> dict:
    return run(d, "save_planning_as_reference")


@router.post("/reference/apply")
def apply_reference(d=Depends(dispatcher)) -> dict:
    return run(d, "apply_reference_planning")
