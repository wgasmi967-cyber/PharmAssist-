from datetime import date
from typing import Literal
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StringConstraints
from typing import Annotated

Day = Literal["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi"]
AbsenceType = Literal["Maladie", "Congé payé", "Congé sans solde", "Formation", "Autre"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Login(StrictModel):
    username: str = Field(min_length=1, max_length=320)
    password: str = Field(min_length=1, max_length=256)


class Identity(BaseModel):
    username: str
    role: Literal["manager", "employee"]
    employee: str | None
    must_change_password: bool


NewPassword = Annotated[str, Field(min_length=12, max_length=256)]
EmployeeEmail = Annotated[str, Field(min_length=3, max_length=320,
    pattern=r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,63}$")]


class EmployeeAccountCreate(StrictModel):
    username: str = Field(min_length=1, max_length=100, pattern=r"^[A-Za-z0-9_.@+-]+$")
    email: EmployeeEmail


class EmployeePasswordReset(StrictModel):
    email: EmployeeEmail | None = None


class EmployeeAccessState(StrictModel):
    enabled: bool = Field(strict=True)


class ChangePassword(StrictModel):
    current_password: str = Field(min_length=1, max_length=256)
    password: NewPassword


class ModifyPlanning(StrictModel):
    employe: str = Field(min_length=1, max_length=100)
    jour: Day
    shift: Literal["matin", "apres_midi"]
    action: Literal["ajouter", "retirer"]


class GeneratePlanning(StrictModel):
    remplacer_existant: bool


class CreateExchange(StrictModel):
    recipient_id: int = Field(gt=0, strict=True)
    offered: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}/(matin|apres_midi)$")
    requested: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}/(matin|apres_midi)$")
    reason: str = Field(default="", max_length=1000)


class ExchangeDecision(StrictModel):
    reason: str = Field(default="", max_length=1000)


Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
PositiveId = Annotated[int, Field(gt=0, strict=True)]


class AttendanceEvent(StrictModel):
    token: str = Field(min_length=32, max_length=128, pattern=r"^[A-Za-z0-9_-]+$")
    event: Literal["START", "FINISH"]
    record_id: int | None = Field(default=None, gt=0, strict=True)


class AttendanceReason(StrictModel):
    reason: Reason


class AttendanceCorrection(AttendanceReason):
    clock_in_at: AwareDatetime
    clock_out_at: AwareDatetime


class AttendanceManualRegistration(AttendanceCorrection):
    employee_id: int = Field(gt=0, strict=True)


class AttendanceReport(AttendanceReason):
    record_id: int | None = Field(default=None, gt=0, strict=True)
    day: date | None = None
    planned_shift: Literal["matin", "apres_midi"] | None = None


class AttendanceProposal(AttendanceReport):
    kind: Literal["missing_start", "missing_finish", "incorrect_times"]
    clock_in_at: AwareDatetime | None = None
    clock_out_at: AwareDatetime


class AttendanceMissingOccurrenceCorrection(AttendanceCorrection):
    employee_id: int = Field(gt=0, strict=True)
    day: date
    planned_shift: Literal["matin", "apres_midi"]
    kind: Literal["missing_start"] = "missing_start"


class AttendanceAdditionalDecision(AttendanceReason):
    employee_id: int = Field(gt=0, strict=True)
    day: date
    approved_seconds: int = Field(ge=0, strict=True)


class AttendanceMonthValidationRequest(StrictModel):
    employee_ids: list[PositiveId] = Field(min_length=1)


class AttendanceQuery(StrictModel):
    period: Literal["day", "week", "month"] = "week"
    day: date | None = None
    employee_id: int | None = Field(default=None, gt=0, strict=True)


class AttendanceEmployeeQuery(StrictModel):
    employee_id: int | None = Field(default=None, gt=0, strict=True)


class AttendanceMonthQuery(StrictModel):
    month: date


class AttendanceRecordCorrectionAction(AttendanceCorrection):
    record_id: int = Field(gt=0, strict=True)


class AttendanceRecordValidationAction(StrictModel):
    record_ids: list[PositiveId] = Field(min_length=1, max_length=100)


class AttendanceCorrectionDecisionAction(AttendanceReason):
    proposal_id: int = Field(gt=0, strict=True)
    approve: bool = Field(strict=True)


class AttendanceMonthValidationAction(AttendanceMonthQuery):
    employee_ids: list[PositiveId] = Field(min_length=1, max_length=100)


class AttendanceMonthReopenAction(AttendanceMonthQuery, AttendanceReason):
    pass


class AttendancePreparedAction(StrictModel):
    operation: Literal[
        "correct_record", "correct_missing", "validate_records", "validate_normal",
        "decide_correction", "decide_additional_hours", "validate_month", "close_month", "reopen_month",
    ]
    arguments: dict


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
    has_photo: bool = False


class DashboardResponse(BaseModel):
    pharmacy: dict[str, str]
    metrics: dict[str, int]
    employees: int
    pde: int
    compliance_score: int
    staffing: list[dict]
    baseline: bool = True
