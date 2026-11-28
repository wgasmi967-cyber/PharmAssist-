from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from test_integration import client_for, database
from app.db.create_user import create_user
from app.repositories.store import StoreRepository


BODY = {"recipient_id": 5, "offered": "2026-11-30/matin", "requested": "2026-11-30/apres_midi"}


def prepare(database, monkeypatch):
    monkeypatch.setattr("app.services.exchange.now", lambda: datetime(2026, 11, 30, 6, tzinfo=timezone.utc))
    with database.begin() as db:
        create_user(db, "julie", "test-password-123", "employee", 5)
        repo = StoreRepository(db)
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
        repo = StoreRepository(db)
        store = repo.load_store()
        store["planning"]["lundi"]["matin"].append("Pierre Moreau")
        repo.save_store(store)
    assert manager.get("/api/exchanges").json()["exchanges"][0]["status"] == "invalidated"
    result = marie.post("/api/exchanges", json=BODY)
    assert result.status_code == 200, result.text
    monkeypatch.setattr("app.services.exchange.now", lambda: datetime(2026, 11, 30, 7, tzinfo=timezone.utc))
    assert marie.get("/api/exchanges").json()["exchanges"][0]["status"] == "expired"
