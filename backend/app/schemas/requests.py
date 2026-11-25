from datetime import date
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

Day = Literal["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi"]
AbsenceType = Literal["Maladie", "Congé payé", "Congé sans solde", "Formation", "Autre"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Login(StrictModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=256)


class Identity(BaseModel):
    username: str
    role: Literal["manager", "employee"]
    employee: str | None


class ModifyPlanning(StrictModel):
    employe: str = Field(min_length=1, max_length=100)
    jour: Day
    shift: Literal["matin", "apres_midi"]
    action: Literal["ajouter", "retirer"]


class GeneratePlanning(StrictModel):
    remplacer_existant: bool


class AbsenceKey(StrictModel):
    employe: str = Field(min_length=1, max_length=100)
    date: date


class CreateAbsence(AbsenceKey):
    type_absence: AbsenceType


class RejectAbsence(AbsenceKey):
    motif: str = Field(default="", max_length=1000)


class ChatRequest(StrictModel):
    message: str = Field(min_length=1, max_length=8000)


class ChatResponse(BaseModel):
    response: str
    actions: list[dict]


class EmployeeResponse(BaseModel):
    id: int
    nom: str
    role: str
    qualifie: bool
    heures_semaine: int
    jours_conge_restants: int
    disponibilites: list[str]


class DashboardResponse(BaseModel):
    pharmacy: dict[str, str]
    metrics: dict[str, int]
    employees: int
    pde: int
    compliance_score: int
    staffing: list[dict]
    baseline: bool = True
