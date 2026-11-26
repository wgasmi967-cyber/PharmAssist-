from datetime import datetime
from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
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


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('manager', 'employee')"),
        CheckConstraint("role = 'manager' OR employee_id IS NOT NULL"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(100), unique=True)
    password_hash: Mapped[str] = mapped_column(Text)
    role: Mapped[str] = mapped_column(String(10))
    employee_id: Mapped[int | None] = mapped_column(ForeignKey("employees.id"), unique=True)


class LoginSession(Base):
    __tablename__ = "login_sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    expires: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    conversation: Mapped[list] = mapped_column(JSON, default=list)


