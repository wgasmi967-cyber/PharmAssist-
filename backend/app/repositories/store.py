"""Relational adapter for the prototype's dictionary contract.

All callers own a transaction. The singleton lock spans load/mutate/save, so
two requests cannot overwrite a leave deduction or a notification append.
"""
import json
from sqlalchemy import delete, select
from sqlalchemy.orm import Session
from app.models.entities import State, Employee, Slot, Assignment, Absence, Notification, Action
from app.repositories.helpers import StoreHelpers
from app.rules.engine import RulesEngine


class StoreRepository(StoreHelpers):
    def __init__(self, db: Session):
        self.db = db
        self._store = None

    def lock(self):
        state = self.db.scalar(select(State).where(State.id == 1).with_for_update())
        if state is None or not state.imported:
            raise RuntimeError("Database not seeded; run python -m app.db.seed")
        return self

    def metadata(self):
        return self.db.get(State, 1).meta

    def employees(self, baseline=True):
        return [{"id": e.id, "nom": e.nom, "role": e.role, "qualifie": e.qualifie,
                 "heures_semaine": e.heures_semaine,
                 "jours_conge_restants": e.baseline_balance if baseline else e.jours_conge_restants,
                 "disponibilites": e.disponibilites}
                for e in self.db.scalars(select(Employee).order_by(Employee.id))]

    def planning(self, scope):
        result = {}
        for slot in self.db.scalars(select(Slot).where(Slot.scope == scope).order_by(Slot.id)):
            result.setdefault(slot.jour, {})[slot.shift] = list(self.db.scalars(
                select(Assignment.label).where(Assignment.slot_id == slot.id).order_by(Assignment.position)))
        return result

    def absences(self, scope):
        names = {e.id: e.nom for e in self.db.scalars(select(Employee))}
        result = []
        for a in self.db.scalars(select(Absence).where(Absence.scope == scope).order_by(Absence.position)):
            item = {"employe": names[a.employee_id], "date": a.date, "type": a.type,
                    "statut": a.statut, "remplacant": names.get(a.replacement_id)}
            if a.motif_refus is not None:
                item["motif_refus"] = a.motif_refus
            result.append(item)
        return result

    def load_store(self):
        if self._store is None:
            self.lock()
            self._store = {
                "planning": self.planning("current"), "planning_reference": self.planning("reference"),
                "absences": self.absences("current"),
                "employes_soldes": {e["nom"]: e["jours_conge_restants"] for e in self.employees(False)},
                "notifications": [{k: getattr(n, k) for k in ("id", "destinataire", "message", "type", "timestamp", "lu")}
                                  for n in self.db.scalars(select(Notification).order_by(Notification.id))],
                "historique_actions": [{"timestamp": a.timestamp, "action": a.action, "details": a.details}
                                       for a in self.db.scalars(select(Action).order_by(Action.id))],
            }
        # JSON persistence returned detached snapshots on every read.
        return json.loads(json.dumps(self._store))

    def write_planning(self, scope, planning):
        slots = list(self.db.scalars(select(Slot).where(Slot.scope == scope)))
        for slot in slots:
            self.db.execute(delete(Assignment).where(Assignment.slot_id == slot.id))
        self.db.execute(delete(Slot).where(Slot.scope == scope))
        employees = {e.nom: e.id for e in self.db.scalars(select(Employee))}
        for day, shifts in planning.items():
            for shift, names in shifts.items():
                slot = Slot(scope=scope, jour=day, shift=shift)
                self.db.add(slot)
                self.db.flush()
                for i, name in enumerate(names):
                    self.db.add(Assignment(slot_id=slot.id, position=i, label=name, employee_id=employees.get(name)))
        self.db.flush()

    def write_absences(self, scope, absences):
        employees = {e.nom: e.id for e in self.db.scalars(select(Employee))}
        existing = {(a.employee_id, a.date): a for a in self.db.scalars(select(Absence).where(Absence.scope == scope))}
        kept = set()
        for position, value in enumerate(absences):
            key = (employees[value["employe"]], value["date"])
            row = existing.get(key)
            if row is None:
                row = Absence(scope=scope, employee_id=key[0], date=key[1])
                self.db.add(row)
            row.position, row.type, row.statut = position, value["type"], value["statut"]
            row.replacement_id = employees.get(value["remplacant"])
            row.motif_refus = value.get("motif_refus")
            kept.add(key)
        for key, row in existing.items():
            if key not in kept:
                self.db.delete(row)
        self.db.flush()

    def save_store(self, store):
        self.lock()
        from app.services.exchange import refresh_exchanges
        refresh_exchanges(self, store)
        self.write_planning("current", store["planning"])
        self.write_planning("reference", store["planning_reference"])
        self.write_absences("current", store["absences"])
        for employee in self.db.scalars(select(Employee)):
            employee.jours_conge_restants = store["employes_soldes"][employee.nom]
        self.db.execute(delete(Notification))
        self.db.execute(delete(Action))
        self.db.add_all([Notification(**n) for n in store["notifications"]])
        self.db.add_all([Action(id=i + 1, **a) for i, a in enumerate(store["historique_actions"])])
        self.db.flush()
        self._store = json.loads(json.dumps(store))

    def reset_store(self):
        from app.db.seed import default_store
        store = default_store()
        self.save_store(store)
        from app.services.audit import record
        record(self.db, "application_reset", {"success": True})
        return store

    def rules(self):
        meta = self.metadata()
        return RulesEngine(self.employees(), self.planning("baseline"), self.absences("baseline"),
                           meta["metrics"], meta["pharmacy"])

    def context(self):
        from app.agent.context import build_context
        meta = self.metadata()
        return build_context(meta["pharmacy"], self.employees(), self.planning("baseline"),
                             self.absences("baseline"), meta["alerts"], meta["metrics"])
