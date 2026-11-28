"""QR events and reviewed attendance records, separate from planning."""
from base64 import b64encode
from datetime import datetime, timedelta, timezone
from secrets import token_urlsafe

from reportlab.graphics import renderSVG
from reportlab.graphics.barcode import createBarcodeDrawing
from sqlalchemy import delete, select

from app.core.auth import digest
from app.core.config import settings
from app.models.entities import Attendance, AttendanceChallenge, AuditEvent, Employee
from app.services.audit import record
from app.services.shift_occurrences import local_date, occurrence, published_shifts, week_start

QR_LIFETIME = timedelta(seconds=45)
QR_REFRESH_SECONDS = 30
EARLY_START = timedelta(hours=1)
PHARMACY_ID = 1
HISTORY_ACTIONS = {"attendance_reported", "attendance_corrected", "attendance_validated", "attendance_reopened"}


class AttendanceError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def now():
    return datetime.now(timezone.utc)


def iso(value):
    return value.astimezone(timezone.utc).isoformat() if value else None


def interval(start, end):
    return (end.astimezone(timezone.utc) - start.astimezone(timezone.utc)).total_seconds() if start and end else None


def actual(row):
    return {"clock_in_at": iso(row.clock_in_at), "clock_out_at": iso(row.clock_out_at)}


def attendance_status(row, instant):
    if row.validated_at:
        return "validated"
    if row.clock_out_at:
        return "pending_review"
    if row.clock_in_at and row.planned_end and instant < row.planned_end:
        return "clocked_in"
    return "incomplete"


class AttendanceService:
    def __init__(self, repository, role, employee_id=None):
        self.repo = repository
        self.db = repository.db
        self.role = role
        self.employee_id = employee_id

    def require_employee(self):
        if self.role != "employee" or not self.employee_id:
            raise AttendanceError(403, "Compte employé requis pour le pointage.")

    def require_manager(self):
        if self.role != "manager":
            raise AttendanceError(403, "Accès réservé au manager.")

    def challenge(self):
        self.require_manager()
        instant = now()
        expires = instant + QR_LIFETIME
        token = token_urlsafe(24)
        self.db.execute(delete(AttendanceChallenge).where(AttendanceChallenge.expires_at <= instant))
        self.db.add(AttendanceChallenge(token_hash=digest(token), pharmacy_id=PHARMACY_ID, expires_at=expires))
        url = settings.allowed_origin.rstrip("/") + "/attendance#qr=" + token
        code = createBarcodeDrawing("QR", value=url, width=260, height=260)
        image = b64encode(renderSVG.drawToString(code).encode()).decode()
        return {"token": token, "image": "data:image/svg+xml;base64," + image,
                "expires_at": iso(expires), "refresh_seconds": QR_REFRESH_SECONDS}

    def get(self, row_id):
        row = self.db.get(Attendance, row_id)
        if row is None or (self.role != "manager" and row.employee_id != self.employee_id):
            raise AttendanceError(404, "Pointage introuvable.")
        return row

    def open_record(self):
        return self.db.scalar(select(Attendance).where(
            Attendance.employee_id == self.employee_id,
            Attendance.clock_in_at.is_not(None), Attendance.clock_out_at.is_(None)))

    def assigned_slots(self, day):
        employee = self.db.get(Employee, self.employee_id)
        return [(key, slot) for key, slot, team in published_shifts(self.repo.planning("current"), day)
                if slot[0] == day and employee.nom in team]

    def event(self, token, event, record_id):
        self.require_employee()
        instant = now()
        hashed = digest(token)
        challenge = self.db.get(AttendanceChallenge, hashed)
        if challenge is None or challenge.pharmacy_id != PHARMACY_ID or instant >= challenge.expires_at:
            raise AttendanceError(422, "QR invalide ou expiré. Scannez le code actuel de la pharmacie.")
        opened = self.open_record()
        if event == "START":
            if record_id is not None:
                raise AttendanceError(422, "L’arrivée ne sélectionne pas de pointage existant.")
            reused = self.db.scalar(select(Attendance.id).where(
                Attendance.employee_id == self.employee_id, Attendance.start_challenge == hashed))
            if opened or reused:
                raise AttendanceError(409, "Une arrivée est déjà enregistrée.")
            day = local_date(instant)
            employee = self.db.get(Employee, self.employee_id)
            if any(a["employe"] == employee.nom and a["date"] == day.isoformat() and a["statut"] == "Validée"
                   for a in self.repo.absences("current")):
                raise AttendanceError(409, "Une absence validée couvre cette date. Signalez le travail au manager.")
            slots = [(key, slot) for key, slot in self.assigned_slots(day)
                     if slot[3] - EARLY_START <= instant < slot[4]]
            eligible = max(slots, key=lambda item: (item[1][3] <= instant, item[1][3]), default=None)
            if eligible is None:
                raise AttendanceError(409, "Aucun créneau éligible. Signalez le travail au manager.")
            key, slot = eligible
            if self.db.scalar(select(Attendance.id).where(
                    Attendance.employee_id == self.employee_id, Attendance.planned_shift == key)) is not None:
                raise AttendanceError(409, "Un pointage existe déjà pour ce créneau.")
            row = Attendance(employee_id=self.employee_id, day=day, planned_shift=key,
                             planned_start=slot[3], planned_end=slot[4], clock_in_at=instant, start_challenge=hashed)
            self.db.add(row)
        else:
            if not opened or record_id != opened.id or instant <= opened.clock_in_at:
                raise AttendanceError(409, "Aucune arrivée ouverte correspondante pour ce départ.")
            if self.db.scalar(select(Attendance.id).where(
                    Attendance.employee_id == self.employee_id, Attendance.finish_challenge == hashed)):
                raise AttendanceError(409, "Ce départ a déjà été enregistré.")
            row = opened
            row.clock_out_at = instant
            row.finish_challenge = hashed
        self.db.flush()
        record(self.db, "attendance_" + event.lower(), {"attendance_id": row.id, "at": iso(instant)})
        return {"succes": True, "attendance": self.view(row, instant)}

    def view(self, row, instant, history=(), include_history=True):
        start, end = row.clock_in_at, row.clock_out_at
        elapsed = interval(start, end)
        planned = interval(row.planned_start, row.planned_end)
        anomalies = []
        if not row.planned_shift:
            anomalies.append("unscheduled")
        if not start:
            anomalies.append("missing_start")
        if start and not end and row.planned_end and instant >= row.planned_end:
            anomalies.append("missing_finish")
        if start and row.planned_start and start != row.planned_start:
            anomalies.append("late_arrival" if start > row.planned_start else "early_arrival")
        if end and row.planned_end and end != row.planned_end:
            anomalies.append("early_departure" if end < row.planned_end else "late_departure")
        last_resolution_or_report = next((entry["action"] for entry in reversed(history)
            if entry["action"] != "attendance_reopened"), None)
        if last_resolution_or_report == "attendance_reported":
            anomalies.append("reported_discrepancy")
        return {
            "id": row.id, "employee_id": row.employee_id, "employee": self.db.get(Employee, row.employee_id).nom,
            "day": row.day.isoformat(), "planned_shift": row.planned_shift,
            "planned_start": iso(row.planned_start), "planned_end": iso(row.planned_end), **actual(row),
            "elapsed_minutes": int(elapsed / 60) if elapsed is not None else None,
            "variance_minutes": int((elapsed - planned) / 60) if elapsed is not None and planned is not None else None,
            "status": attendance_status(row, instant), "anomalies": anomalies,
            "validated_at": iso(row.validated_at), "history": list(history) if include_history else [],
        }

    def list(self, include_history=True):
        instant = now()
        query = select(Attendance).order_by(Attendance.day.desc(), Attendance.id.desc())
        if self.role != "manager":
            self.require_employee()
            query = query.where(Attendance.employee_id == self.employee_id)
        rows = list(self.db.scalars(query))
        history = {}
        if rows:
            logs = select(AuditEvent).where(AuditEvent.action.in_(HISTORY_ACTIONS),
                AuditEvent.details["attendance_id"].as_integer().in_([row.id for row in rows])).order_by(AuditEvent.id)
            for entry in self.db.scalars(logs):
                details = dict(entry.details)
                row_id = details.pop("attendance_id")
                history.setdefault(row_id, []).append({
                    "action": entry.action, "at": iso(entry.timestamp), "actor_role": entry.actor.get("role"), **details,
                })
        return {"records": [self.view(row, instant, history.get(row.id, ()), include_history) for row in rows]}

    def report(self, reason, record_id=None, day=None, planned_shift=None):
        self.require_employee()
        instant = now()
        today = local_date(instant)
        if record_id:
            if day or planned_shift:
                raise AttendanceError(422, "Choisissez un pointage existant ou une date.")
            row = self.get(record_id)
        else:
            if not day or day > today:
                raise AttendanceError(422, "Choisissez la date du travail à signaler.")
            key, start, end = None, None, None
            if planned_shift:
                if week_start(day) != week_start(today):
                    raise AttendanceError(422, "Seul le planning de la semaine en cours est disponible.")
                key = f"{day.isoformat()}/{planned_shift}"
                matches = dict(self.assigned_slots(day))
                if key not in matches or matches[key][3] > instant:
                    raise AttendanceError(422, "Ce créneau n’est pas éligible au signalement.")
                _, _, _, start, end = occurrence(key)
                row = self.db.scalar(select(Attendance).where(Attendance.employee_id == self.employee_id,
                                                            Attendance.planned_shift == key))
            else:
                row = self.db.scalar(select(Attendance).where(Attendance.employee_id == self.employee_id,
                    Attendance.day == day, Attendance.planned_shift.is_(None), Attendance.clock_in_at.is_(None)))
            if row is None:
                row = Attendance(employee_id=self.employee_id, day=day, planned_shift=key,
                                 planned_start=start, planned_end=end)
                self.db.add(row)
                self.db.flush()
        record(self.db, "attendance_reported", {"attendance_id": row.id, "reason": reason})
        return {"succes": True, "attendance": self.view(row, instant)}

    def correct(self, row_id, clock_in_at, clock_out_at, reason):
        self.require_manager()
        row = self.get(row_id)
        instant = now()
        if row.validated_at:
            raise AttendanceError(409, "Rouvrez le pointage validé avant de le corriger.")
        if attendance_status(row, instant) == "clocked_in":
            raise AttendanceError(409, "Le créneau est en cours. Attendez le départ ou la fin prévue.")
        if (clock_out_at <= clock_in_at or clock_out_at > instant or local_date(clock_in_at) != row.day):
            raise AttendanceError(422, "Vérifiez la date d’arrivée et l’ordre des horaires.")
        overlap = self.db.scalar(select(Attendance.id).where(
            Attendance.employee_id == row.employee_id, Attendance.id != row.id, Attendance.clock_in_at < clock_out_at,
            (Attendance.clock_out_at > clock_in_at) | Attendance.clock_out_at.is_(None)).limit(1))
        if overlap:
            raise AttendanceError(409, "Cette correction chevauche un autre pointage de l’employé.")
        before = actual(row)
        row.clock_in_at, row.clock_out_at = clock_in_at, clock_out_at
        record(self.db, "attendance_corrected", {"attendance_id": row.id, "reason": reason,
                                                 "before": before, "after": actual(row)})
        return {"succes": True, "attendance": self.view(row, instant)}

    def review(self, row_id, reopen=False, reason=None):
        self.require_manager()
        row = self.get(row_id)
        instant = now()
        if not row.clock_out_at or bool(row.validated_at) != reopen:
            raise AttendanceError(409, "L’état du pointage ne permet pas cette décision.")
        before = {"validated_at": iso(row.validated_at), "validator_id": row.validator_id}
        row.validated_at = None if reopen else instant
        row.validator_id = None if reopen else self.db.info["actor"]["id"]
        record(self.db, "attendance_reopened" if reopen else "attendance_validated", {
            "attendance_id": row.id, "reason": reason, "before": before,
            "after": {"validated_at": iso(row.validated_at), "validator_id": row.validator_id},
        })
        return {"succes": True, "attendance": self.view(row, instant)}
