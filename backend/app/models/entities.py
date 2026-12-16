from datetime import date, datetime
from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, JSON, LargeBinary, String, Text, UniqueConstraint, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class State(Base):
    __tablename__ = "application_state"
    id: Mapped[int] = mapped_column(primary_key=True)
    imported: Mapped[bool] = mapped_column(default=False)
    meta: Mapped[dict] = mapped_column(JSON)


class Employee(Base):
    __tablename__ = "employees"
    id: Mapped[int] = mapped_column(primary_key=True)
    nom: Mapped[str] = mapped_column(String(100), unique=True)
    role: Mapped[str] = mapped_column(String(100))
    qualifie: Mapped[bool] = mapped_column(Boolean)
    heures_semaine: Mapped[int] = mapped_column(Integer)
    jours_conge_restants: Mapped[int] = mapped_column(Integer)
    baseline_balance: Mapped[int] = mapped_column(Integer)
    disponibilites: Mapped[list] = mapped_column(JSON)


class EmployeePhoto(Base):
    __tablename__ = "employee_photos"
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), primary_key=True)
    image: Mapped[bytes] = mapped_column(LargeBinary)


class Slot(Base):
    __tablename__ = "planning_slots"
    __table_args__ = (UniqueConstraint("scope", "jour", "shift"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    scope: Mapped[str] = mapped_column(String(12), index=True)
    jour: Mapped[str] = mapped_column(String(16))
    shift: Mapped[str] = mapped_column(String(16))


class Assignment(Base):
    __tablename__ = "planning_assignments"
    slot_id: Mapped[int] = mapped_column(ForeignKey("planning_slots.id", ondelete="CASCADE"), primary_key=True)
    position: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int | None] = mapped_column(ForeignKey("employees.id"), index=True)
    # Preserves the generator's no-PDE marker as well as the exact source name.
    label: Mapped[str] = mapped_column(String(150))


class Absence(Base):
    __tablename__ = "absences"
    __table_args__ = (UniqueConstraint("scope", "employee_id", "date"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    scope: Mapped[str] = mapped_column(String(12), index=True)
    position: Mapped[int] = mapped_column(Integer)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), index=True)
    date: Mapped[str] = mapped_column(String(10))
    type: Mapped[str] = mapped_column(String(30))
    statut: Mapped[str] = mapped_column(String(20), index=True)
    replacement_id: Mapped[int | None] = mapped_column(ForeignKey("employees.id"))
    motif_refus: Mapped[str | None] = mapped_column(Text)


class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    destinataire: Mapped[str] = mapped_column(String(100), index=True)
    message: Mapped[str] = mapped_column(Text)
    type: Mapped[str] = mapped_column(String(20))
    timestamp: Mapped[str] = mapped_column(String(20))
    lu: Mapped[bool] = mapped_column(Boolean)


class Action(Base):
    __tablename__ = "actions"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    timestamp: Mapped[str] = mapped_column(String(20))
    action: Mapped[str] = mapped_column(String(60), index=True)
    details: Mapped[dict] = mapped_column(JSON)


class AuditEvent(Base):
    __tablename__ = "audit_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    action: Mapped[str] = mapped_column(String(60))
    actor: Mapped[dict] = mapped_column(JSON)
    details: Mapped[dict] = mapped_column(JSON)


class ShiftExchange(Base):
    __tablename__ = "shift_exchanges"
    __table_args__ = (
        CheckConstraint("requester_id <> recipient_id AND offered <> requested"),
        CheckConstraint("status IN ('pending_acceptance', 'pending_approval', 'approved', 'rejected', "
                        "'declined', 'cancelled', 'expired', 'invalidated')"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    requester_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), index=True)
    recipient_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), index=True)
    offered: Mapped[str] = mapped_column(String(24))
    requested: Mapped[str] = mapped_column(String(24))
    snapshots: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(20), index=True)
    reason: Mapped[str] = mapped_column(Text)
    decision_reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reviewer_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))


class AttendanceChallenge(Base):
    __tablename__ = "attendance_qr_challenges"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    pharmacy_id: Mapped[int] = mapped_column(ForeignKey("application_state.id"))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class Attendance(Base):
    __tablename__ = "attendance_records"
    __table_args__ = (
        Index("ix_attendance_records_employee_id_planned_shift", "employee_id", "planned_shift"),
        UniqueConstraint("employee_id", "start_challenge"),
        UniqueConstraint("employee_id", "finish_challenge"),
        CheckConstraint("clock_out_at IS NULL OR (clock_in_at IS NOT NULL AND clock_out_at > clock_in_at)"),
        CheckConstraint("validated_at IS NULL OR clock_out_at IS NOT NULL"),
        Index("uq_attendance_open", "employee_id", unique=True,
              postgresql_where=text("clock_in_at IS NOT NULL AND clock_out_at IS NULL")),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), index=True)
    day: Mapped[date] = mapped_column(Date, index=True)
    planned_shift: Mapped[str | None] = mapped_column(String(24))
    planned_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    planned_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    clock_in_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    clock_out_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    original_clock_in_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    original_clock_out_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    start_challenge: Mapped[str | None] = mapped_column(String(64))
    finish_challenge: Mapped[str | None] = mapped_column(String(64))
    validated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    validator_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))


class AttendanceCorrectionProposal(Base):
    __tablename__ = "attendance_correction_proposals"
    __table_args__ = (
        CheckConstraint("kind IN ('missing_start', 'missing_finish', 'incorrect_times')",
                        name="ck_attendance_proposal_kind"),
        CheckConstraint("record_id IS NOT NULL OR (planned_shift IS NOT NULL AND kind = 'missing_start')",
                        name="ck_attendance_proposal_target"),
        CheckConstraint("clock_out_at > clock_in_at", name="ck_attendance_proposal_interval"),
        CheckConstraint(
            "(status = 'pending' AND decided_at IS NULL AND reviewer_id IS NULL AND decision_reason IS NULL "
            "AND result_record_id IS NULL) OR "
            "(status IN ('approved', 'rejected') AND decided_at IS NOT NULL AND reviewer_id IS NOT NULL "
            "AND decision_reason IS NOT NULL AND (result_record_id IS NOT NULL) = (status = 'approved'))",
            name="ck_attendance_proposal_decision",
        ),
        Index("ix_attendance_correction_proposals_status_employee", "status", "employee_id"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"))
    record_id: Mapped[int | None] = mapped_column(ForeignKey("attendance_records.id"))
    result_record_id: Mapped[int | None] = mapped_column(ForeignKey("attendance_records.id"))
    day: Mapped[date] = mapped_column(Date)
    planned_shift: Mapped[str | None] = mapped_column(String(24))
    kind: Mapped[str] = mapped_column(String(20))
    clock_in_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    clock_out_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    target_snapshot: Mapped[dict] = mapped_column(JSON)
    reason: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(10))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reviewer_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    decision_reason: Mapped[str | None] = mapped_column(Text)


class AdditionalHoursDecision(Base):
    __tablename__ = "attendance_additional_hours"
    __table_args__ = (
        CheckConstraint("approved_seconds >= 0 AND approved_seconds <= eligible_seconds"),
        Index("ix_additional_hours_employee_day", "employee_id", "day"),
        Index("uq_additional_hours_active", "employee_id", "day", unique=True,
              postgresql_where=text("superseded_at IS NULL")),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"))
    day: Mapped[date] = mapped_column(Date)
    eligible_seconds: Mapped[int] = mapped_column(Integer)
    approved_seconds: Mapped[int] = mapped_column(Integer)
    source_hash: Mapped[str] = mapped_column(String(64))
    reason: Mapped[str] = mapped_column(Text)
    reviewer_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    superseded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AttendanceMonthValidation(Base):
    __tablename__ = "attendance_month_validations"
    __table_args__ = (UniqueConstraint("employee_id", "month"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"))
    month: Mapped[date] = mapped_column(Date)
    source_hash: Mapped[str] = mapped_column(String(64))
    validated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    validator_id: Mapped[int] = mapped_column(ForeignKey("users.id"))


class AttendanceMonthClose(Base):
    __tablename__ = "attendance_month_closings"
    __table_args__ = (UniqueConstraint("month", "version"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    month: Mapped[date] = mapped_column(Date)
    version: Mapped[int] = mapped_column(Integer)
    snapshot: Mapped[dict] = mapped_column(JSON)
    closed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    closer_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    reopened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reopener_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    reopen_reason: Mapped[str | None] = mapped_column(Text)


class AttendanceActionProposal(Base):
    __tablename__ = "attendance_action_proposals"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    operation: Mapped[str] = mapped_column(String(40))
    arguments: Mapped[dict] = mapped_column(JSON)
    source_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    result: Mapped[dict | None] = mapped_column(JSON)


class ChatActionProposal(Base):
    __tablename__ = "chat_action_proposals"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    operation: Mapped[str] = mapped_column(String(50))
    arguments: Mapped[dict] = mapped_column(JSON)
    source_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    result: Mapped[dict | None] = mapped_column(JSON)


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('manager', 'employee')"),
        CheckConstraint("role = 'manager' OR employee_id IS NOT NULL"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(100), unique=True)
    email: Mapped[str | None] = mapped_column(String(320))
    password_hash: Mapped[str | None] = mapped_column(Text)
    must_change_password: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    temporary_password_expires: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    role: Mapped[str] = mapped_column(String(10))
    employee_id: Mapped[int | None] = mapped_column(ForeignKey("employees.id"), unique=True)
    enabled: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))


class LoginSession(Base):
    __tablename__ = "login_sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    expires: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    conversation: Mapped[list] = mapped_column(JSON, default=list)


class DocumentRequest(Base):
    __tablename__ = "document_requests"
    __table_args__ = (CheckConstraint("status IN ('OPEN', 'COMPLETED', 'CANCELLED')"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), index=True)
    category: Mapped[str] = mapped_column(String(40))
    description: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(12), default="OPEN")
    requested_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint("status IN ('PENDING_REVIEW', 'APPROVED', 'REJECTED', 'ARCHIVED')"),
        CheckConstraint("version > 0"),
        CheckConstraint("file_size > 0"),
        CheckConstraint("employee_id IS NOT NULL OR employee_visible = false"),
        UniqueConstraint("previous_document_id"),
        Index("ix_documents_employee_category_status", "employee_id", "category", "status"),
        Index("ix_documents_uploaded_at", "uploaded_at"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    employee_id: Mapped[int | None] = mapped_column(ForeignKey("employees.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    original_filename: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(40))
    storage_key: Mapped[str] = mapped_column(String(100), unique=True)
    mime_type: Mapped[str] = mapped_column(String(40))
    file_size: Mapped[int] = mapped_column(Integer)
    checksum: Mapped[str] = mapped_column(String(64))
    version: Mapped[int] = mapped_column(Integer)
    previous_document_id: Mapped[int | None] = mapped_column(ForeignKey("documents.id"))
    document_request_id: Mapped[int | None] = mapped_column(ForeignKey("document_requests.id"), index=True)
    absence_id: Mapped[int | None] = mapped_column(ForeignKey("absences.id"))
    attendance_correction_id: Mapped[int | None] = mapped_column(ForeignKey("attendance_correction_proposals.id"))
    employee_visible: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(20))
    uploaded_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rejection_reason: Mapped[str | None] = mapped_column(Text)


