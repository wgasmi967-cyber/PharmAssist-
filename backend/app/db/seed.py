import argparse
import json
from copy import deepcopy
from pathlib import Path
from sqlalchemy import select, text
from app.db.defaults import EMPLOYES, PLANNING_SEMAINE, ABSENCES, PHARMACIE, METRIQUES, ALERTES
from app.db.session import SessionLocal
from app.models.entities import State, Employee
from app.repositories.store import StoreRepository


def default_store():
    return {"planning": deepcopy(PLANNING_SEMAINE), "absences": deepcopy(ABSENCES),
            "employes_soldes": {e["nom"]: e["jours_conge_restants"] for e in EMPLOYES},
            "planning_reference": {}, "notifications": [], "historique_actions": []}


def seed(db, path=None):
    # Serializes initial imports before the singleton row exists.
    db.execute(text("SELECT pg_advisory_xact_lock(781234)"))
    if db.get(State, 1):
        return False
    payload = default_store()
    if path:
        payload.update(json.loads(Path(path).read_text(encoding="utf-8")))
    db.add(State(id=1, imported=True, meta={"pharmacy": PHARMACIE, "metrics": METRIQUES, "alerts": ALERTES,
        "forecast": [dict(mois=m, charge=c) for m, c in zip(
            ["Jan", "Fév", "Mar", "Avr", "Mai", "Jun", "Jul", "Aoû", "Sep", "Oct", "Nov", "Déc"],
            [75, 70, 90, 72, 68, 65, 60, 55, 78, 82, 88, 95])] }))
    for e in EMPLOYES:
        db.add(Employee(**e, baseline_balance=e["jours_conge_restants"]))
    db.flush()
    repository = StoreRepository(db).lock()
    repository.write_planning("baseline", PLANNING_SEMAINE)
    repository.write_absences("baseline", ABSENCES)
    repository.save_store(payload)
    # Explicit source IDs must not leave PostgreSQL's sequence behind.
    db.execute(text("SELECT setval(pg_get_serial_sequence('employees', 'id'), (SELECT max(id) FROM employees))"))
    return True


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--json", default=str(Path(__file__).resolve().parents[2] / "seed/prototype.json"))
    args = parser.parse_args()
    with SessionLocal.begin() as db:
        print("Imported" if seed(db, args.json) else "Already imported; no data changed")
