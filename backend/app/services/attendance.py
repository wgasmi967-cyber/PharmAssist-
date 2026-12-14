"""QR events and reviewed attendance records, separate from planning."""
from base64 import b64encode
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from secrets import token_urlsafe

from reportlab.graphics import renderSVG
from reportlab.graphics.barcode import createBarcodeDrawing
from sqlalchemy import delete, select

from app.core.auth import digest
from app.core.config import settings
from app.models.entities import Attendance, AttendanceChallenge, AttendanceCorrectionProposal, AuditEvent, Employee
from app.services.audit import record
from app.services.shift_occurrences import local_date, occurrence, published_shifts, week_start

QR_LIFETIME = timedelta(seconds=45)
QR_REFRESH_SECONDS = 30
EARLY_START = timedelta(hours=1)
UNSCHEDULED_OPEN_REVIEW_AFTER = timedelta(hours=24)
PHARMACY_ID = 1
REPORT_RESOLUTION_ACTIONS = {"attendance_reported", "attendance_corrected", "attendance_validated",
                             "attendance_registered_manually"}
ATTENDANCE_REVISION_ACTIONS = {"attendance_start", "attendance_finish", "attendance_corrected",
                               "attendance_validated", "attendance_reopened", "attendance_validation_invalidated"}
HISTORY_ACTIONS = REPORT_RESOLUTION_ACTIONS | {
    "attendance_reopened", "attendance_validation_invalidated", "attendance_correction_submitted",
    "attendance_correction_approved", "attendance_correction_rejected",
}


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


def check_closed_interval(start, end, instant):
    if (start is None or end is None or start.utcoffset() is None or end.utcoffset() is None
            or interval(start, end) <= 0 or end.astimezone(timezone.utc) > instant):
        raise AttendanceError(422, "Vérifiez la date d’arrivée et l’ordre des horaires.")


def correction_reason(reason):
    if not reason or not 1 <= len(reason.strip()) <= 1000:
        raise AttendanceError(422, "Saisissez un motif de correction.")
    return reason.strip()


def correction_proposal_view(proposal):
    return {
        "id": proposal.id, "employee_id": proposal.employee_id, "record_id": proposal.record_id,
        "result_record_id": proposal.result_record_id, "day": proposal.day.isoformat(),
        "planned_shift": proposal.planned_shift, "kind": proposal.kind, **actual(proposal),
        "before": {field: proposal.target_snapshot[field] for field in ("clock_in_at", "clock_out_at")},
        "planned_start": proposal.target_snapshot["planned_start"], "planned_end": proposal.target_snapshot["planned_end"],
        "reason": proposal.reason, "status": proposal.status, "created_at": iso(proposal.created_at),
        "decided_at": iso(proposal.decided_at), "reviewer_id": proposal.reviewer_id,
        "decision_reason": proposal.decision_reason,
    }


def attendance_status(row, instant, planned_end):
    if row.validated_at:
        return "validated"
    if row.clock_out_at:
        return "pending_review"
    if row.clock_in_at:
        deadline = planned_end or row.clock_in_at + UNSCHEDULED_OPEN_REVIEW_AFTER
        if instant < deadline:
            return "clocked_in"
    return "incomplete"


def published_bounds(planning, day, employees):
    ids_by_name = {name: eid for eid, name in employees.items()}
    return {(ids_by_name[name], key): (start, end)
            for key, (_, _, _, start, end), team in published_shifts(planning, day)
            for name in team if name in ids_by_name}


def planned_snapshots(rows):
    candidates = [row for row in rows if row.planned_shift and row.planned_start and row.planned_end
                  and row.planned_end > row.planned_start]
    # Prefer the earliest effective session with a complete snapshot, then an existing report.
    candidates.sort(key=lambda row: (row.clock_in_at is None, row.clock_in_at, row.id))
    snapshots = {}
    for row in candidates:
        snapshots.setdefault((row.employee_id, row.planned_shift), row)
    return snapshots


def planned_review(rows, instant, published, snapshots):
    by_shift = defaultdict(list)
    for row in rows:
        if row.planned_shift and row.clock_in_at:
            by_shift[row.employee_id, row.planned_shift].append(row)

    planned_bounds = {**published, **{key: (row.planned_start, row.planned_end) for key, row in snapshots.items()}}
    anomalies = defaultdict(list)
    variance_minutes = {}
    for key, sessions in by_shift.items():
        first = min(sessions, key=lambda row: row.clock_in_at)
        last = max(sessions, key=lambda row: row.clock_in_at)
        planned_start, planned_end = planned_bounds.setdefault(key, (first.planned_start, first.planned_end))
        if not last.clock_out_at and planned_end and instant >= planned_end:
            anomalies[last.id].append("missing_finish")
        if planned_start and first.clock_in_at != planned_start:
            anomalies[first.id].append("late_arrival" if first.clock_in_at > planned_start else "early_arrival")
        if last.clock_out_at and planned_end and last.clock_out_at != planned_end:
            anomalies[last.id].append("early_departure" if last.clock_out_at < planned_end else "late_departure")
        planned = interval(planned_start, planned_end)
        if planned is not None and all(row.clock_out_at for row in sessions):
            elapsed = sum(interval(row.clock_in_at, row.clock_out_at) for row in sessions)
            variance_minutes[last.id] = int((elapsed - planned) / 60)
    return planned_bounds, anomalies, variance_minutes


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

    def require_open_interval(self, start, end=None):
        from app.services.attendance_management import ensure_unclosed_interval
        ensure_unclosed_interval(self, start, end)

    def challenge(self):
        self.repo.lock()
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

    def assigned_slots(self, day, employee_id=None, *, include_previous=False):
        employee = self.db.get(Employee, employee_id or self.employee_id)
        planning = self.repo.planning("current")
        days = (day - timedelta(days=1), day) if include_previous else (day,)
        return [(key, slot) for start_day in days for key, slot, team in published_shifts(planning, start_day)
                if slot[0] == start_day and employee.nom in team]

    def planned_snapshot(self, employee_id, instant):
        slots = [(key, slot) for key, slot in self.assigned_slots(local_date(instant), employee_id, include_previous=True)
                 if slot[3] - EARLY_START <= instant < slot[4]]
        eligible = max(slots, key=lambda item: (item[1][3] <= instant, item[1][3]), default=None)
        if eligible is None:
            return None, None, None
        key, slot = eligible
        return key, slot[3], slot[4]

    def require_no_overlap(self, employee_id, start, end=None, exclude_id=None):
        # Attendance writes share the application-state lock held by the repository dependency.
        query = select(Attendance.id).where(
            Attendance.employee_id == employee_id, Attendance.clock_in_at.is_not(None),
            (Attendance.clock_out_at > start) | Attendance.clock_out_at.is_(None),
        )
        if end is not None:
            query = query.where(Attendance.clock_in_at < end)
        if exclude_id is not None:
            query = query.where(Attendance.id != exclude_id)
        if self.db.scalar(query.limit(1)) is not None:
            raise AttendanceError(409, "Cet intervalle chevauche un autre pointage de l’employé.")

    def approved_absences(self):
        return {(a["employe"], a["date"]) for a in self.approved_absence_rows()}

    def approved_absence_rows(self):
        return [a for a in self.repo.absences("current") if a["statut"] == "Validée"]

    def planned_review_for(self, row, instant):
        peers = list(self.db.scalars(select(Attendance).where(
            Attendance.employee_id == row.employee_id, Attendance.planned_shift == row.planned_shift,
        )))
        return self.review_with_current_planning(peers, instant)

    def review_with_current_planning(self, rows, instant):
        snapshots = planned_snapshots(rows)
        today = local_date(instant)
        monday = week_start(today)
        start = monday.isoformat()
        end = (monday + timedelta(days=7)).isoformat()
        unresolved = {row.employee_id for row in rows if row.planned_shift
                      and start <= row.planned_shift.split("/")[0] < end
                      and (row.employee_id, row.planned_shift) not in snapshots}
        published = {}
        if unresolved:
            names = dict(self.db.execute(select(Employee.id, Employee.nom).where(Employee.id.in_(unresolved))).all())
            published = published_bounds(self.repo.planning("current"), today, names)
        return planned_review(rows, instant, published, snapshots)

    def event(self, token, event, record_id):
        self.repo.lock()
        self.require_employee()
        instant = now()
        hashed = digest(token)
        challenge = self.db.get(AttendanceChallenge, hashed)
        if challenge is None or challenge.pharmacy_id != PHARMACY_ID or instant >= challenge.expires_at:
            raise AttendanceError(422, "QR invalide ou expiré. Scannez le code actuel de la pharmacie.")
        opened = self.open_record()
        if event == "START":
            self.require_open_interval(instant)
            if record_id is not None:
                raise AttendanceError(422, "L’arrivée ne sélectionne pas de pointage existant.")
            reused = self.db.scalar(select(Attendance.id).where(
                Attendance.employee_id == self.employee_id, Attendance.start_challenge == hashed))
            if opened or reused:
                raise AttendanceError(409, "Une arrivée est déjà enregistrée.")
            self.require_no_overlap(self.employee_id, instant)
            key, planned_start, planned_end = self.planned_snapshot(self.employee_id, instant)
            row = Attendance(employee_id=self.employee_id, day=local_date(instant), planned_shift=key,
                             planned_start=planned_start, planned_end=planned_end, clock_in_at=instant,
                             original_clock_in_at=instant, start_challenge=hashed)
            self.db.add(row)
        else:
            if not opened or record_id != opened.id or instant <= opened.clock_in_at:
                raise AttendanceError(409, "Aucune arrivée ouverte correspondante pour ce départ.")
            self.require_open_interval(opened.clock_in_at, instant)
            if self.db.scalar(select(Attendance.id).where(
                    Attendance.employee_id == self.employee_id, Attendance.finish_challenge == hashed)):
                raise AttendanceError(409, "Ce départ a déjà été enregistré.")
            row = opened
            self.require_no_overlap(self.employee_id, row.clock_in_at, instant, row.id)
            row.clock_out_at = row.original_clock_out_at = instant
            row.finish_challenge = hashed
        self.db.flush()
        attendance = self.view(row, instant)
        details = {"attendance_id": row.id, "at": iso(instant)}
        if "approved_absence_conflict" in attendance["anomalies"]:
            details["approved_absence_conflict"] = True
        record(self.db, "attendance_" + event.lower(), details)
        return {"succes": True, "attendance": attendance}

    def view(self, row, instant, history=(), include_history=True, approved_absences=None, shift_review=None,
             *, employee_name=None):
        start, end = row.clock_in_at, row.clock_out_at
        elapsed = interval(start, end)
        employee = employee_name if employee_name is not None else self.db.get(Employee, row.employee_id).nom
        planned_start, planned_end = row.planned_start, row.planned_end
        anomalies = []
        if not row.planned_shift:
            anomalies.append("unscheduled")
        if not start:
            anomalies.append("missing_start")
        elif not end and not planned_end and instant >= start + UNSCHEDULED_OPEN_REVIEW_AFTER:
            anomalies.append("missing_finish")
        variance = None
        if row.planned_shift:
            if shift_review is None:
                shift_review = self.planned_review_for(row, instant)
            planned_bounds, shift_anomalies, shift_variance = shift_review
            planned_start, planned_end = planned_bounds.get(
                (row.employee_id, row.planned_shift), (planned_start, planned_end),
            )
            anomalies.extend(shift_anomalies.get(row.id, ()))
            variance = shift_variance.get(row.id)
        if start:
            absences = self.approved_absences() if approved_absences is None else approved_absences
            first_day = local_date(start).isoformat()
            last_work = end.astimezone(timezone.utc) - timedelta(microseconds=1) if end else max(start, instant)
            last_day = local_date(last_work).isoformat()
            if any(name == employee and first_day <= day <= last_day for name, day in absences):
                anomalies.append("approved_absence_conflict")
        last_resolution_or_report = next((entry["action"] for entry in reversed(history)
            if entry["action"] in REPORT_RESOLUTION_ACTIONS), None)
        if last_resolution_or_report == "attendance_reported":
            anomalies.append("reported_discrepancy")
        return {
            "id": row.id, "employee_id": row.employee_id, "employee": employee,
            "day": row.day.isoformat(), "planned_shift": row.planned_shift,
            "planned_start": iso(planned_start), "planned_end": iso(planned_end), **actual(row),
            "original_clock_in_at": iso(row.original_clock_in_at),
            "original_clock_out_at": iso(row.original_clock_out_at),
            "elapsed_minutes": int(elapsed / 60) if elapsed is not None else None,
            "variance_minutes": variance,
            "status": attendance_status(row, instant, planned_end), "anomalies": anomalies,
            "validated_at": iso(row.validated_at), "history": list(history) if include_history else [],
        }

    def history_for(self, rows):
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
        return history

    def list(self, include_history=True):
        instant = now()
        query = select(Attendance).order_by(Attendance.day.desc(), Attendance.id.desc())
        if self.role != "manager":
            self.require_employee()
            query = query.where(Attendance.employee_id == self.employee_id)
        rows = list(self.db.scalars(query))
        history = self.history_for(rows)
        absences = self.approved_absences() if rows else set()
        shift_review = self.review_with_current_planning(rows, instant)
        return {"records": [self.view(row, instant, history.get(row.id, ()), include_history, absences, shift_review)
                            for row in rows]}

    def report(self, reason, record_id=None, day=None, planned_shift=None):
        self.repo.lock()
        self.require_employee()
        instant = now()
        today = local_date(instant)
        if record_id:
            if day or planned_shift:
                raise AttendanceError(422, "Choisissez un pointage existant ou une date.")
            row = self.get(record_id)
            self.require_open_interval(row.clock_in_at or row.planned_start or datetime.combine(row.day, datetime.min.time(), timezone.utc),
                                       row.clock_out_at or row.planned_end)
        else:
            if not day or day > today:
                raise AttendanceError(422, "Choisissez la date du travail à signaler.")
            self.require_open_interval(datetime.combine(day, datetime.min.time(), timezone.utc))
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
                    Attendance.planned_shift == key).order_by(Attendance.id.desc()).limit(1))
            else:
                row = self.db.scalar(select(Attendance).where(Attendance.employee_id == self.employee_id,
                    Attendance.day == day, Attendance.planned_shift.is_(None), Attendance.clock_in_at.is_(None))
                    .order_by(Attendance.id.desc()).limit(1))
            if row is None:
                row = Attendance(employee_id=self.employee_id, day=day, planned_shift=key,
                                 planned_start=start, planned_end=end)
                self.db.add(row)
                self.db.flush()
        record(self.db, "attendance_reported", {"attendance_id": row.id, "reason": reason})
        return {"succes": True, "attendance": self.view(row, instant)}

    def register_manual(self, employee_id, clock_in_at, clock_out_at, reason):
        self.repo.lock()
        self.require_manager()
        if not reason or not (1 <= len(reason.strip()) <= 1000):
            raise AttendanceError(422, "Saisissez un motif de pointage.")
        if self.db.get(Employee, employee_id) is None:
            raise AttendanceError(404, "Employé introuvable.")
        instant = now()
        check_closed_interval(clock_in_at, clock_out_at, instant)
        self.require_open_interval(clock_in_at, clock_out_at)
        self.require_no_overlap(employee_id, clock_in_at, clock_out_at)
        day = local_date(clock_in_at)
        key, planned_start, planned_end = None, None, None
        if week_start(day) == week_start(local_date(instant)):
            key, planned_start, planned_end = self.planned_snapshot(employee_id, clock_in_at)
        row = Attendance(employee_id=employee_id, day=day, planned_shift=key,
                         planned_start=planned_start, planned_end=planned_end,
                         clock_in_at=clock_in_at, clock_out_at=clock_out_at)
        self.db.add(row)
        self.db.flush()
        record(self.db, "attendance_registered_manually", {
            "attendance_id": row.id, "reason": reason.strip(), "after": actual(row),
        })
        return {"succes": True, "attendance": self.view(row, instant)}

    def correct(self, row_id, clock_in_at, clock_out_at, reason):
        self.repo.lock()
        self.require_manager()
        row = self.get(row_id)
        if row.validated_at:
            raise AttendanceError(409, "Rouvrez le pointage validé avant de le corriger.")
        reason = correction_reason(reason)
        instant = now()
        self.validate_correction(row, clock_in_at, clock_out_at, instant)
        self.apply_correction(row, clock_in_at, clock_out_at, reason)
        return {"succes": True, "attendance": self.view(row, instant)}

    def correct_missing_occurrence(self, employee_id, day, planned_shift, clock_in_at, clock_out_at, reason):
        self.repo.lock()
        self.require_manager()
        reason = correction_reason(reason)
        instant = now()
        row = self.missing_occurrence(employee_id, day, planned_shift, instant)
        self.validate_correction(row, clock_in_at, clock_out_at, instant)
        self.apply_correction(row, clock_in_at, clock_out_at, reason)
        return {"succes": True, "attendance": self.view(row, instant)}

    def missing_occurrence(self, employee_id, day, planned_shift, instant):
        employee = self.db.get(Employee, employee_id)
        if employee is None:
            raise AttendanceError(404, "Employé introuvable.")
        if not day or not planned_shift or week_start(day) != week_start(local_date(instant)):
            raise AttendanceError(422, "Sélectionnez un créneau du planning de la semaine en cours.")
        key = f"{day.isoformat()}/{planned_shift}"
        slot = dict(self.assigned_slots(day, employee_id)).get(key)
        if not slot or slot[4] > instant or (employee.nom, day.isoformat()) in self.approved_absences():
            raise AttendanceError(422, "Ce créneau n’est pas éligible à la correction.")
        if self.db.scalar(select(Attendance.id).where(
                Attendance.employee_id == employee_id, Attendance.planned_shift == key).limit(1)) is not None:
            raise AttendanceError(409, "Un pointage existe déjà pour ce créneau.")
        return Attendance(employee_id=employee_id, day=day, planned_shift=key,
                          planned_start=slot[3], planned_end=slot[4])

    def validate_correction(self, row, clock_in_at, clock_out_at, instant):
        check_closed_interval(clock_in_at, clock_out_at, instant)
        self.require_open_interval(row.clock_in_at or row.planned_start or clock_in_at,
                                   row.clock_out_at or row.planned_end or clock_out_at)
        self.require_open_interval(clock_in_at, clock_out_at)
        if row.clock_in_at and not row.clock_out_at:
            planned_end = row.planned_end
            if row.planned_shift:
                planned_bounds, _, _ = self.planned_review_for(row, instant)
                _, planned_end = planned_bounds[row.employee_id, row.planned_shift]
            if planned_end and instant < planned_end:
                raise AttendanceError(409, "Le créneau est en cours. Attendez le départ ou la fin prévue.")
        if row.id is None:
            if (local_date(clock_in_at) < row.day or clock_in_at >= row.planned_end
                    or clock_out_at <= row.planned_start):
                raise AttendanceError(422, "Les horaires doivent recouper le créneau sélectionné.")
        elif local_date(clock_in_at) != row.day:
            raise AttendanceError(422, "Vérifiez la date d’arrivée et l’ordre des horaires.")
        self.require_no_overlap(row.employee_id, clock_in_at, clock_out_at, row.id)

    def invalidate_correction_reviews(self, row, reason, proposal_id):
        affected = [row] if row.validated_at else []
        if row.planned_shift:
            affected.extend(self.db.scalars(select(Attendance).where(
                Attendance.employee_id == row.employee_id, Attendance.planned_shift == row.planned_shift,
                Attendance.id != row.id, Attendance.validated_at.is_not(None),
            )))
        for peer in affected:
            before = {"validated_at": iso(peer.validated_at), "validator_id": peer.validator_id}
            peer.validated_at = peer.validator_id = None
            record(self.db, "attendance_validation_invalidated", {
                "attendance_id": peer.id, "correction_record_id": row.id, "proposal_id": proposal_id,
                "reason": reason, "before": before, "after": {"validated_at": None, "validator_id": None},
            })

    def apply_correction(self, row, clock_in_at, clock_out_at, reason, proposal_id=None):
        before = actual(row)
        if row.id is None:
            row.day = local_date(clock_in_at)
            self.db.add(row)
        row.clock_in_at, row.clock_out_at = clock_in_at, clock_out_at
        self.db.flush()
        after = actual(row)
        if before != after:
            self.invalidate_correction_reviews(row, reason, proposal_id)
        details = {"attendance_id": row.id, "reason": reason, "before": before, "after": after}
        if proposal_id is not None:
            details["proposal_id"] = proposal_id
        record(self.db, "attendance_corrected", details)

    def correction_target_snapshot(self, row):
        revision = None
        if row.id is not None:
            revision = self.db.scalar(select(AuditEvent.id).where(
                AuditEvent.action.in_(ATTENDANCE_REVISION_ACTIONS),
                AuditEvent.details["attendance_id"].as_integer() == row.id,
            ).order_by(AuditEvent.id.desc()).limit(1))
        return {
            **actual(row), "day": row.day.isoformat(), "planned_shift": row.planned_shift,
            "planned_start": iso(row.planned_start), "planned_end": iso(row.planned_end),
            "validated_at": iso(row.validated_at), "validator_id": row.validator_id, "revision": revision,
        }

    def proposed_start(self, row, kind, clock_in_at):
        if kind == "missing_start" and not row.clock_in_at:
            return clock_in_at
        if kind == "incorrect_times" and row.clock_in_at and row.clock_out_at:
            return clock_in_at
        if kind == "missing_finish" and row.clock_in_at and not row.clock_out_at:
            if clock_in_at is not None and clock_in_at != row.clock_in_at:
                raise AttendanceError(422, "Une demande de départ manquant conserve l’heure d’arrivée.")
            return row.clock_in_at
        raise AttendanceError(409, "L’état du pointage ne correspond pas au type de correction.")

    def propose_correction(self, kind, clock_in_at, clock_out_at, reason, record_id=None, day=None, planned_shift=None):
        self.repo.lock()
        self.require_employee()
        reason = correction_reason(reason)
        instant = now()
        if record_id is not None:
            if day is not None or planned_shift is not None:
                raise AttendanceError(422, "Choisissez un pointage existant ou un créneau.")
            row = self.get(record_id)
        else:
            if kind != "missing_start":
                raise AttendanceError(422, "Sélectionnez un pointage existant pour ce type de correction.")
            row = self.missing_occurrence(self.employee_id, day, planned_shift, instant)
        clock_in_at = self.proposed_start(row, kind, clock_in_at)
        self.validate_correction(row, clock_in_at, clock_out_at, instant)
        if clock_in_at == row.clock_in_at and clock_out_at == row.clock_out_at:
            raise AttendanceError(422, "Indiquez un horaire différent du pointage actuel.")
        proposal = AttendanceCorrectionProposal(
            employee_id=self.employee_id, record_id=row.id, day=row.day, planned_shift=row.planned_shift, kind=kind,
            clock_in_at=clock_in_at, clock_out_at=clock_out_at, reason=reason,
            target_snapshot=self.correction_target_snapshot(row), status="pending", created_at=instant,
        )
        self.db.add(proposal)
        self.db.flush()
        details = self.correction_proposal_details(proposal, row.id)
        record(self.db, "attendance_correction_submitted", {**details, "proposed": actual(proposal)})
        return {"succes": True, "proposal": correction_proposal_view(proposal)}

    def pending_corrections(self):
        self.require_manager()
        pending = select(AttendanceCorrectionProposal).where(AttendanceCorrectionProposal.status == "pending")
        return {"proposals": [correction_proposal_view(p) for p in self.db.scalars(
            pending.order_by(AttendanceCorrectionProposal.id),
        )]}

    def correction_requests(self, employee_id=None):
        query = select(AttendanceCorrectionProposal).order_by(AttendanceCorrectionProposal.id.desc())
        if self.role == "manager":
            if employee_id is not None:
                query = query.where(AttendanceCorrectionProposal.employee_id == employee_id)
        else:
            self.require_employee()
            if employee_id not in (None, self.employee_id):
                raise AttendanceError(403, "Accès réservé à vos demandes.")
            query = query.where(AttendanceCorrectionProposal.employee_id == self.employee_id)
        return {"proposals": [correction_proposal_view(p) for p in self.db.scalars(query)]}

    def correction_proposal_details(self, proposal, row_id):
        return {
            "proposal_id": proposal.id, "attendance_id": row_id, "employee_id": proposal.employee_id,
            "day": proposal.day.isoformat(), "planned_shift": proposal.planned_shift,
            "kind": proposal.kind, "reason": proposal.reason,
        }

    def proposal_target(self, proposal, instant):
        stale = "Le pointage ou le créneau a changé depuis la demande."
        try:
            if proposal.record_id is not None:
                row = self.get(proposal.record_id)
            else:
                _, planned_shift = proposal.planned_shift.split("/")
                row = self.missing_occurrence(proposal.employee_id, proposal.day, planned_shift, instant)
        except AttendanceError as exc:
            raise AttendanceError(409, stale) from exc
        if row.employee_id != proposal.employee_id or self.correction_target_snapshot(row) != proposal.target_snapshot:
            raise AttendanceError(409, stale)
        return row

    def decide_correction(self, proposal_id, *, approve, reason):
        self.repo.lock()
        self.require_manager()
        reason = correction_reason(reason)
        proposal = self.db.get(AttendanceCorrectionProposal, proposal_id)
        if proposal is None:
            raise AttendanceError(404, "Demande de correction introuvable.")
        if proposal.status != "pending":
            raise AttendanceError(409, "Cette demande de correction a déjà été traitée.")
        instant = now()
        attendance = None
        if approve:
            row = self.proposal_target(proposal, instant)
            self.validate_correction(row, proposal.clock_in_at, proposal.clock_out_at, instant)
            self.apply_correction(row, proposal.clock_in_at, proposal.clock_out_at, reason, proposal.id)
            attendance = self.view(row, instant)
            proposal.result_record_id = row.id
        proposal.status = "approved" if approve else "rejected"
        proposal.decided_at = instant
        proposal.reviewer_id = self.db.info["actor"]["id"]
        proposal.decision_reason = reason
        record(self.db, "attendance_correction_" + proposal.status, {
            **self.correction_proposal_details(proposal, proposal.result_record_id or proposal.record_id),
            "decision_reason": reason,
        })
        return {"succes": True, "proposal": correction_proposal_view(proposal), "attendance": attendance}

    def review(self, row_id, reopen=False, reason=None):
        self.repo.lock()
        self.require_manager()
        row = self.get(row_id)
        self.require_open_interval(row.clock_in_at or row.planned_start,
                                   row.clock_out_at or row.planned_end)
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
