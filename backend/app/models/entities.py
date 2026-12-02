from datetime import date, datetime
from sqlalchemy import Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, JSON, String, Text, UniqueConstraint, text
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
        UniqueConstraint("employee_id", "planned_shift"),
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
    start_challenge: Mapped[str | None] = mapped_column(String(64))
    finish_challenge: Mapped[str | None] = mapped_column(String(64))
    validated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    validator_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))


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


