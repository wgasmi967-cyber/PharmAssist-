from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field


AttendancePeriod = Literal["day", "week", "month"]


class AttendancePeriodResponse(BaseModel):
    period: AttendancePeriod
    period_start: date
    period_end: date  # Exclusive pharmacy-local date
    timezone: str
    published_week_start: date | None


class ApprovedAbsence(BaseModel):
    date: date
    type: str


class EmployeeTimesheet(BaseModel):
    employee_id: int
    employee: str
    attendance_ids: list[int]
    actual_seconds: int
    planned_seconds: int | None
    positive_difference_seconds: int | None
    negative_difference_seconds: int | None
    pending_count: int
    open_count: int
    incomplete_count: int
    missing_shift_count: int
    approved_absences: list[ApprovedAbsence]
    planned_reference: Literal["current_published", "partial_current_published", "attendance_snapshots", "unavailable"]
    contractual_reference: Literal["unavailable"] = "unavailable"
    approved_additional_seconds: int = 0
    additional_hours: list[dict] = Field(default_factory=list)


class TimesheetsResponse(AttendancePeriodResponse):
    employees: list[EmployeeTimesheet]


class AttendanceException(BaseModel):
    attendance_id: int | None
    employee_id: int
    employee: str
    day: date
    planned_shift: str | None
    planned_start: datetime | None
    planned_end: datetime | None
    status: Literal["validated", "pending_review", "clocked_in", "incomplete"]
    reasons: list[str]


class AttendanceExceptionsResponse(AttendancePeriodResponse):
    exceptions: list[AttendanceException]
