from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import pytest
from sqlalchemy import select

from test_integration import client_for, database
from app.db.create_user import create_user
from app.repositories.store import StoreRepository
from app.models.entities import AuditEvent
from app.services.dispatch import Dispatcher


BODY = {"recipient_id": 5, "offered": "2026-11-30/matin", "requested": "2026-11-30/apres_midi"}


def prepare(database, monkeypatch):
    monkeypatch.setattr("app.services.exchange.now", lambda: datetime(2026, 11, 30, 6, tzinfo=timezone.utc))
    with database.begin() as db:
        create_user(db, "julie", "test-password-123", "employee", 5)
        repo = StoreRepository(db).lock()
        store = repo.load_store()
        store["planning"] = {"lundi": {
            "matin": ["Sophie Martin", "Marie Leroy"], "apres_midi": ["Sophie Martin", "Julie Bernard"],
        }}
        repo.save_store(store)
    return client_for("marie"), client_for("julie"), client_for()


def test_exchange_requires_both_decisions_and_commits_once(database, monkeypatch):
    marie, julie, manager = prepare(database, monkeypatch)
    initial = manager.get("/api/planning").json()
    result = marie.post("/api/exchanges", json=BODY)
    assert result.status_code == 200, result.text
    path = f"/api/exchanges/{result.json()['exchange']['id']}"
    assert manager.post(path + "/approve").status_code == 409
    assert marie.post(path + "/accept").status_code == 403
    assert julie.post(path + "/accept").json()["exchange"]["status"] == "pending_approval"
    assert manager.get("/api/planning").json() == initial
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda _: client_for().post(path + "/approve").status_code, range(2)))
    assert sorted(results) == [200, 409]
    assert manager.get("/api/planning").json()["planning"]["lundi"] == {
        "matin": ["Sophie Martin", "Julie Bernard"], "apres_midi": ["Sophie Martin", "Marie Leroy"]}
    assert any("approuvé" in n["message"] for n in julie.get("/api/notifications").json()["notifications"])


def test_competition_expiry_and_changed_roster(database, monkeypatch):
    marie, julie, manager = prepare(database, monkeypatch)
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda _: client_for("marie").post("/api/exchanges", json=BODY), range(2)))
    assert sorted(r.status_code for r in results) == [200, 409]
    row = next(r.json()["exchange"] for r in results if r.status_code == 200)
    assert julie.post(f"/api/exchanges/{row['id']}/accept").status_code == 200
    with database.begin() as db:
        repo = StoreRepository(db).lock()
        store = repo.load_store()
        store["planning"]["lundi"]["matin"].append("Pierre Moreau")
        repo.save_store(store)
    assert manager.get("/api/exchanges").json()["exchanges"][0]["status"] == "invalidated"
    result = marie.post("/api/exchanges", json=BODY)
    assert result.status_code == 200, result.text
    monkeypatch.setattr("app.services.exchange.now", lambda: datetime(2026, 11, 30, 7, tzinfo=timezone.utc))
    assert marie.get("/api/exchanges").json()["exchanges"][0]["status"] == "expired"


def test_decline_cancel_reject_preserve_assignments_and_history(database, monkeypatch):
    marie, julie, manager = prepare(database, monkeypatch)
    original = manager.get("/api/planning").json()
    for client, action, status in ((julie, "decline", "declined"), (marie, "cancel", "cancelled"),
                                   (manager, "reject", "rejected")):
        row = marie.post("/api/exchanges", json=BODY).json()["exchange"]
        path = f"/api/exchanges/{row['id']}"
        if action == "reject":
            assert julie.post(path + "/accept").status_code == 200
        assert client.post(f"{path}/{action}", json={"reason": "Motif de test"}).json()["exchange"]["status"] == status
        assert manager.get("/api/planning").json() == original
    assert len(manager.get("/api/exchanges").json()["exchanges"]) == 3
    with database.begin() as db:
        audit = list(db.scalars(select(AuditEvent).where(AuditEvent.action == "shift_exchange_rejected")))
        assert len(audit) == 1 and audit[0].details["reason"] == "Motif de test"
        assert Dispatcher(StoreRepository(db), "manager").execute_json("create_shift_exchange", BODY).find("Seul") >= 0


def test_rule_failure_and_approval_rollback(database, monkeypatch):
    marie, julie, manager = prepare(database, monkeypatch)
    original = manager.get("/api/planning").json()
    assert marie.post("/api/exchanges", json={**BODY, "offered": "2026-12-07/matin"}).status_code == 422
    assert julie.post("/api/exchanges", json={**BODY, "recipient_id": 3}).status_code == 422
    row = marie.post("/api/exchanges", json=BODY).json()["exchange"]
    path = f"/api/exchanges/{row['id']}"
    assert julie.post(path + "/accept").status_code == 200
    write = StoreRepository.write_planning

    def fail(repo, scope, planning):
        write(repo, scope, planning)
        if scope == "current":
            raise RuntimeError("injected failure after writing planning")

    with monkeypatch.context() as patch:
        patch.setattr(StoreRepository, "write_planning", fail)
        with pytest.raises(RuntimeError, match="injected failure"):
            manager.post(path + "/approve")
    assert manager.get("/api/planning").json() == original
    assert manager.get("/api/exchanges").json()["exchanges"][0]["status"] == "pending_approval"
    with database.begin() as db:
        assert db.scalar(select(AuditEvent).where(AuditEvent.action == "shift_exchange_approved")) is None


def test_absent_pharmacist_does_not_satisfy_swap_coverage(database, monkeypatch):
    marie, _, manager = prepare(database, monkeypatch)
    with database.begin() as db:
        create_user(db, "pierre", "test-password-123", "employee", 6)
        repo = StoreRepository(db).lock()
        store = repo.load_store()
        store["planning"]["lundi"]["apres_midi"].append("Pierre Moreau")
        store["absences"].append({"employe": "Sophie Martin", "date": "2026-11-30",
                                  "type": "Maladie", "statut": "Validée", "remplacant": None})
        repo.save_store(store)
    original = manager.get("/api/planning").json()
    result = marie.post("/api/exchanges", json={**BODY, "recipient_id": 6})
    assert result.status_code == 422
    assert "Aucun pharmacien" in result.json()["detail"]
    assert manager.get("/api/planning").json() == original
