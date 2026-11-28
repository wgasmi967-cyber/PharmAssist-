from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from fastapi.testclient import TestClient

from test_integration import client_for, database
from app.core.auth import digest
from app.db.create_user import create_user
from app.main import app
from app.models.entities import AttendanceChallenge, State
from app.repositories.store import StoreRepository
from app.services.dispatch import Dispatcher


def clock(monkeypatch, hour, minute=0, day=30):
    monkeypatch.setattr("app.services.attendance.now",
                        lambda: datetime(2026, 11, day, hour, minute, tzinfo=timezone.utc))


def issue(manager):
    response = manager.post("/api/attendance/challenge")
    assert response.status_code == 200, response.text
    assert response.json()["image"].startswith("data:image/png;base64,") or response.json()["image"].startswith("data:image/svg+xml;base64,")
    return response.json()["token"]


def event(client, token, kind, **extra):
    return client.post("/api/attendance/events", json={"token": token, "event": kind, **extra})


def test_qr_authenticity_expiry_and_concurrent_attendance(database, monkeypatch):
    clock(monkeypatch, 7)
    employee, manager = client_for("marie"), client_for()
    token = issue(manager)
    assert employee.post("/api/attendance/challenge").status_code == 403
    anonymous = TestClient(app, headers={"X-PharmAssist": "1"})
    assert event(anonymous, token, "START").status_code == 401
    assert event(manager, token, "START").status_code == 403
    assert event(employee, token + "x", "START").status_code == 422
    assert event(employee, token, "START", employee_id=4).status_code == 422
    assert event(employee, token, "PAUSE").status_code == 422
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda _: event(client_for("marie"), token, "START"), range(2)))
    assert sorted(r.status_code for r in results) == [200, 409]
    row = next(r.json()["attendance"] for r in results if r.status_code == 200)
    assert row["clock_in_at"].startswith("2026-11-30T07:00:00")
    assert row["planned_shift"] == "2026-11-30/matin"
    clock(monkeypatch, 11, 10)
    assert event(employee, token, "FINISH", record_id=row["id"]).status_code == 422
    finish_token = issue(manager)
    result = event(employee, finish_token, "FINISH", record_id=row["id"])
    assert result.status_code == 200, result.text
    assert result.json()["attendance"]["elapsed_minutes"] == 250
    assert result.json()["attendance"]["variance_minutes"] == 10
    assert event(employee, finish_token, "FINISH", record_id=row["id"]).status_code == 409
    assert len(employee.get("/api/attendance").json()["records"]) == 1


def test_review_corrections_validation_reopen_and_exception(database, monkeypatch):
    clock(monkeypatch, 7)
    employee, manager = client_for("marie"), client_for()
    started = event(employee, issue(manager), "START").json()["attendance"]
    path = f"/api/attendance/{started['id']}"
    clock(monkeypatch, 11, 15)
    assert "missing_finish" in manager.get("/api/attendance").json()["records"][0]["anomalies"]
    values = {"clock_in_at": "2026-11-30T07:00:00Z", "clock_out_at": "2026-11-30T10:50:00Z"}
    assert employee.post(path + "/correct", json={**values, "reason": "Test"}).status_code == 403
    assert manager.post(path + "/correct", json={**values, "reason": " "}).status_code == 422
    assert manager.post(path + "/validate").status_code == 409
    fixed = manager.post(path + "/correct", json={**values, "reason": "Départ constaté"})
    assert fixed.status_code == 200, fixed.text
    assert "early_departure" in fixed.json()["attendance"]["anomalies"]
    assert manager.post(path + "/validate").status_code == 200
    assert manager.post(path + "/correct", json={**values, "reason": "Test"}).status_code == 409
    assert employee.post("/api/attendance/reports", json={
        "record_id": started["id"], "reason": "Vérifier mon heure de départ",
    }).status_code == 200
    assert "reported_discrepancy" in manager.get("/api/attendance").json()["records"][0]["anomalies"]
    assert manager.post(path + "/reopen", json={"reason": "Nouvelle vérification"}).status_code == 200
    history = employee.get("/api/attendance").json()["records"][0]["history"]
    assert any(item["action"] == "attendance_corrected" and item["after"]["clock_out_at"] for item in history)
    assert any(item["action"] == "attendance_reopened" for item in history)
    report = employee.post("/api/attendance/reports", json={"day": "2026-11-30", "reason": "Travail hors planning"})
    assert report.status_code == 200, report.text
    assert "unscheduled" in report.json()["attendance"]["anomalies"]
    assert report.json()["attendance"]["clock_in_at"] is None


def test_qr_is_shared_but_attendance_and_agent_are_employee_scoped(database, monkeypatch):
    clock(monkeypatch, 7)
    with database.begin() as db:
        create_user(db, "julie", "test-password-123", "employee", 5)
    marie, julie, manager = client_for("marie"), client_for("julie"), client_for()
    wrong_scope = issue(manager)
    with database.begin() as db:
        db.add(State(id=2, imported=True, meta={}))
        db.flush()
        db.get(AttendanceChallenge, digest(wrong_scope)).pharmacy_id = 2
    assert event(marie, wrong_scope, "START").status_code == 422
    token = issue(manager)
    for client in (marie, julie):
        result = event(client, token, "START")
        assert result.status_code == 200, result.text
    assert len(manager.get("/api/attendance").json()["records"]) == 2
    marie_id = marie.get("/api/attendance").json()["records"][0]["id"]
    assert julie.post("/api/attendance/reports", json={"record_id": marie_id, "reason": "Test"}).status_code == 404
    with database.begin() as db:
        agent = Dispatcher(StoreRepository(db).lock(), "employee", "Marie Leroy", 3)
        assert [row["employee_id"] for row in agent.execute("list_attendance", {})["records"]] == [3]
        assert "erreur" in agent.execute_json("list_attendance", {"employee_id": 5})
        assert "erreur" in agent.execute_json("attendance_start", {"token": token})


def test_unscheduled_exception_uses_elapsed_time_across_midnight_and_dst(database, monkeypatch):
    clock(monkeypatch, 5, 59)
    employee, manager = client_for("marie"), client_for()
    assert event(employee, issue(manager), "START").status_code == 409
    assert employee.get("/api/attendance").json()["records"] == []
    report = employee.post("/api/attendance/reports", json={"day": "2026-10-24", "reason": "Travail signalé"})
    path = f"/api/attendance/{report.json()['attendance']['id']}/correct"
    result = manager.post(path, json={
        "clock_in_at": "2026-10-24T23:30:00+02:00", "clock_out_at": "2026-10-25T02:30:00+01:00",
        "reason": "Vérification du changement d’heure",
    })
    assert result.status_code == 200, result.text
    assert result.json()["attendance"]["elapsed_minutes"] == 240
    assert result.json()["attendance"]["variance_minutes"] is None
