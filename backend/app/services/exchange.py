"""Reciprocal exchange lifecycle under the existing application-state lock."""
from copy import deepcopy
from datetime import datetime, timezone

from sqlalchemy import or_, select

from app.models.entities import Employee, ShiftExchange, User
from app.rules.engine import JOURS_REPOS_OBLIGATOIRES, MAX_HEURES_JOUR
from app.services.audit import record
from app.services.shift_occurrences import local_date, occurrence, published_shifts, week_start

PENDING = {"pending_acceptance", "pending_approval"}
STATUS_FR = {
    "pending_acceptance": "en attente du collègue", "pending_approval": "en attente du manager",
    "approved": "approuvé", "rejected": "rejeté", "declined": "refusé", "cancelled": "annulé",
    "expired": "expiré", "invalidated": "invalidé",
}


class ExchangeError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def now():
    return datetime.now(timezone.utc)


def snapshot(planning, key):
    _, day, shift, starts, ends = occurrence(key)
    return {"team": planning.get(day, {}).get(shift, []), "start": starts.isoformat(), "end": ends.isoformat()}


def simulate(repo, store, requester, recipient, offered, requested):
    first, second = occurrence(offered), occurrence(requested)
    date_a, day_a, shift_a, start_a, end_a = first
    date_b, day_b, shift_b, start_b, end_b = second
    planning = deepcopy(store["planning"])
    team_a = planning.get(day_a, {}).get(shift_a, [])
    team_b = planning.get(day_b, {}).get(shift_b, [])
    if team_a.count(requester) != 1 or team_b.count(recipient) != 1:
        return None, ["Les affectations demandées ne figurent plus au planning."]
    if recipient in team_a or requester in team_b:
        return None, ["Un employé est déjà affecté au créneau qu’il recevrait."]
    absences = {(a["employe"], a["date"]) for a in store["absences"] if a["statut"] == "Validée"}
    for employee, day in ((requester, date_a), (recipient, date_b), (recipient, date_a), (requester, date_b)):
        if (employee, day.isoformat()) in absences:
            return None, [f"{employee} a une absence validée le {day.isoformat()}."]
    team_a[team_a.index(requester)] = recipient
    team_b[team_b.index(recipient)] = requester
    rules = repo.rules()
    covered = {}
    for day, weekday, shift, team in ((date_a, day_a, shift_a, team_a), (date_b, day_b, shift_b, team_b)):
        covered.setdefault(weekday, {})[shift] = [name for name in team if (name, day.isoformat()) not in absences]
    rules.planning = covered
    errors = [r["message"] for r in rules.check_pde_presence() if r["type"] == "violation"]
    rules.planning = planning
    employees = {requester, recipient}
    errors.extend(r["message"] for r in rules.check_disponibilites()
                  if (r["details"]["employe"], r["details"]["jour"]) in {(recipient, day_a), (requester, day_b)})
    errors.extend(r["message"] for r in rules.check_heures_semaine()
                  if r["niveau"] == "rouge" and r["details"]["employe"] in employees)
    shifts = list(published_shifts(planning, date_a))
    for employee, weekday, start, end in ((recipient, day_a, start_a, end_a), (requester, day_b, start_b, end_b)):
        intervals = [(slot[3], slot[4]) for _, slot, team in shifts if slot[1] == weekday and employee in team]
        if weekday in JOURS_REPOS_OBLIGATOIRES or sum((b - a).total_seconds() for a, b in intervals) > MAX_HEURES_JOUR * 3600:
            errors.append(f"{employee} : contrainte de repos ou durée journalière dépassée le {weekday}.")
        if sum(a < end and start < b for a, b in intervals) > 1:
            errors.append(f"{employee} : créneaux simultanés le {weekday}.")
    return planning, errors


def active(repo):
    return list(repo.db.scalars(select(ShiftExchange).where(ShiftExchange.status.in_(PENDING))))


def names_for(repo, row):
    return repo.db.get(Employee, row.requester_id).nom, repo.db.get(Employee, row.recipient_id).nom


def mark(repo, store, row, status, instant, reason=None):
    row.status = status
    row.decision_reason = reason
    if status == "pending_approval":
        row.accepted_at = instant
    else:
        row.reviewed_at = instant
    record(repo.db, "shift_exchange_" + status, {"exchange_id": row.id, "reason": reason})
    for name in names_for(repo, row):
        repo.add_notification(store, name, f"Échange de créneaux n°{row.id} : {STATUS_FR[status]}.")


def stale_reason(repo, store, row, instant):
    if instant >= row.expires_at:
        return "expired", "Le premier cr?neau a commencé."
    if row.snapshots != {key: snapshot(store["planning"], key) for key in (row.offered, row.requested)}:
        return "invalidated", "Une affectation ou un horaire a changé."
    _, errors = simulate(repo, store, *names_for(repo, row), row.offered, row.requested)
    return ("invalidated", " ".join(errors)) if errors else None


def refresh_exchanges(repo, store, instant=None):
    """Apply lifecycle transitions only inside a locked mutation."""
    instant = instant or now()
    changed = False
    for row in active(repo):
        result = stale_reason(repo, store, row, instant)
        if result:
            mark(repo, store, row, result[0], instant, result[1])
            changed = True
    return changed


def refresh_for_read(repo, instant):
    rows = active(repo)
    if not rows:
        return
    store = repo.load_store()
    if any(stale_reason(repo, store, row, instant) for row in rows):
        repo.lock()
        store = repo.load_store()
        if refresh_exchanges(repo, store, instant):
            repo.save_store(store)


class ExchangeService:
    def __init__(self, repository, role, employee_id=None):
        self.repo = repository
        self.role = role
        self.employee_id = employee_id

    def view(self, row):
        requester, recipient = names_for(self.repo, row)
        validated = row.status in PENDING
        return {
            "id": row.id, "requester": requester, "recipient": recipient, "offered": row.offered,
            "requested": row.requested, "status": row.status, "reason": row.reason,
            "decision_reason": row.decision_reason, "created_at": row.created_at.isoformat(),
            "expires_at": row.expires_at.isoformat(),
            "accepted_at": row.accepted_at.isoformat() if row.accepted_at else None,
            "reviewed_at": row.reviewed_at.isoformat() if row.reviewed_at else None,
            "reviewer_id": row.reviewer_id,
            "actions": self.actions(row),
            "validation": "Affectations, disponibilités, absences, couverture PDE, repos et durées vérifiés."
            if validated and self.role == "manager" else None,
        }

    def actions(self, row):
        if self.role == "manager":
            return ["approve", "reject"] if row.status == "pending_approval" else []
        if self.employee_id == row.requester_id and row.status in PENDING:
            return ["cancel"]
        if self.employee_id == row.recipient_id and row.status == "pending_acceptance":
            return ["accept", "decline"]
        return []

    def list(self):
        if self.role != "manager" and not self.employee_id:
            raise ExchangeError(403, "Compte employé requis.")
        instant = now()
        refresh_for_read(self.repo, instant)
        query = select(ShiftExchange).order_by(ShiftExchange.id.desc())
        if self.role != "manager":
            query = query.where(or_(ShiftExchange.requester_id == self.employee_id,
                                    ShiftExchange.recipient_id == self.employee_id))
        return {"exchanges": [self.view(row) for row in self.repo.db.scalars(query)]}

    def options(self):
        if self.role != "employee" or not self.employee_id:
            raise ExchangeError(403, "Compte employé requis.")
        instant = now()
        refresh_for_read(self.repo, instant)
        store = self.repo.load_store()
        reserved = {key for row in active(self.repo) for key in (row.offered, row.requested)}
        employees = {e.nom: e for e in self.repo.db.scalars(
            select(Employee).join(User, User.employee_id == Employee.id).where(User.role == "employee"))}
        return {"employee_id": self.employee_id, "assignments": [
            {"key": key, "employee_id": employees[name].id, "employee": name}
            for key, slot, team in published_shifts(store["planning"], local_date(instant))
            if slot[3] > instant and key not in reserved for name in team if name in employees
        ]}

    def create(self, recipient_id, offered, requested, reason=""):
        self.repo.lock()
        if self.role != "employee" or not self.employee_id:
            raise ExchangeError(403, "Seul un employé peut demander un échange.")
        if recipient_id == self.employee_id or offered == requested:
            raise ExchangeError(422, "Choisissez deux employés et deux créneaux distincts.")
        instant = now()
        try:
            slots = [occurrence(key) for key in (offered, requested)]
        except ValueError as exc:
            raise ExchangeError(422, "Créneau invalide.") from exc
        if any(week_start(slot[0]) != week_start(local_date(instant)) or slot[3] <= instant for slot in slots):
            raise ExchangeError(422, "Choisissez deux créneaux futurs du planning publié cette semaine.")
        recipient = self.repo.db.scalar(select(Employee).join(User, User.employee_id == Employee.id)
                                        .where(Employee.id == recipient_id, User.role == "employee"))
        if recipient is None:
            raise ExchangeError(422, "Collègue sans compte employé.")
        requester = self.repo.db.get(Employee, self.employee_id)
        store = self.repo.load_store()
        if refresh_exchanges(self.repo, store, instant):
            self.repo.save_store(store)
        if any({offered, requested} & {row.offered, row.requested} for row in active(self.repo)):
            raise ExchangeError(409, "Un échange est déjà en cours pour un de ces créneaux.")
        _, errors = simulate(self.repo, store, requester.nom, recipient.nom, offered, requested)
        if errors:
            raise ExchangeError(422, " ".join(errors))
        row = ShiftExchange(requester_id=self.employee_id, recipient_id=recipient_id, offered=offered,
                            requested=requested, status="pending_acceptance", reason=reason.strip(),
                            snapshots={key: snapshot(store["planning"], key) for key in (offered, requested)},
                            created_at=instant, expires_at=min(slot[3] for slot in slots))
        self.repo.db.add(row)
        self.repo.db.flush()
        record(self.repo.db, "shift_exchange_created", {"exchange_id": row.id})
        self.repo.add_notification(store, recipient.nom, f"Demande d’échange n°{row.id} de {requester.nom}.")
        self.repo.save_store(store)
        return {"succes": True, "exchange": self.view(row)}

    def decide(self, exchange_id, action, reason=""):
        self.repo.lock()
        instant = now()
        store = self.repo.load_store()
        row = self.repo.db.get(ShiftExchange, exchange_id)
        if row is None or (self.role != "manager" and self.employee_id not in {row.requester_id, row.recipient_id}):
            raise ExchangeError(404, "Échange introuvable.")
        authorized = (
            self.role == "manager" if action in {"approve", "reject"}
            else self.role == "employee" and self.employee_id == (
                row.requester_id if action == "cancel" else row.recipient_id)
        )
        if not authorized:
            raise ExchangeError(403, "Action non autorisée sur cet échange.")
        was_pending = row.status in PENDING
        if refresh_exchanges(self.repo, store, instant):
            self.repo.save_store(store)
        if was_pending and row.status in {"invalidated", "expired"}:
            return {"succes": False, "erreur": row.decision_reason, "exchange": self.view(row)}
        if action not in self.actions(row):
            raise ExchangeError(409, "Cette décision est incompatible avec l’état de l’échange.")
        status = {"accept": "pending_approval", "decline": "declined", "cancel": "cancelled",
                  "approve": "approved", "reject": "rejected"}[action]
        if action == "approve":
            planning, errors = simulate(self.repo, store, *names_for(self.repo, row), row.offered, row.requested)
            if errors:
                mark(self.repo, store, row, "invalidated", instant, " ".join(errors))
                self.repo.save_store(store)
                return {"succes": False, "erreur": row.decision_reason, "exchange": self.view(row)}
            store["planning"] = planning
        if self.role == "manager":
            row.reviewer_id = self.repo.db.info["actor"]["id"]
        mark(self.repo, store, row, status, instant, reason.strip() or None)
        self.repo.save_store(store)
        return {"succes": True, "exchange": self.view(row)}
