from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, time, timezone

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import text

from test_integration import BACKEND, client_for, database
from app.core.auth import digest
from app.core.config import settings
from app.db.create_user import create_user
from app.main import app
from app.models.entities import Absence, Attendance, AttendanceChallenge, State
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
    tokens = (token, issue(manager))
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda qr: event(client_for("marie"), qr, "START"), tokens))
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
    report = employee.post("/api/attendance/reports", json={"day": "2026-10-24", "reason": "Travail signalé"})
    path = f"/api/attendance/{report.json()['attendance']['id']}/correct"
    result = manager.post(path, json={
        "clock_in_at": "2026-10-24T23:30:00+02:00", "clock_out_at": "2026-10-25T02:30:00+01:00",
        "reason": "Vérification du changement d’heure",
    })
    assert result.status_code == 200, result.text
    assert result.json()["attendance"]["elapsed_minutes"] == 240
    assert result.json()["attendance"]["variance_minutes"] is None


def test_same_shift_allows_multiple_sessions_but_rejects_qr_replay(database, monkeypatch):
    clock(monkeypatch, 7)
    employee, manager = client_for("marie"), client_for()
    token = issue(manager)
    first = event(employee, token, "START").json()["attendance"]
    monkeypatch.setattr("app.services.attendance.now",
                        lambda: datetime(2026, 11, 30, 7, 0, 20, tzinfo=timezone.utc))
    finish_token = issue(manager)
    closed = event(employee, finish_token, "FINISH", record_id=first["id"])
    assert closed.status_code == 200, closed.text
    assert event(employee, token, "START").status_code == 409
    second = event(employee, issue(manager), "START")
    assert second.status_code == 200, second.text
    row = second.json()["attendance"]
    assert row["id"] != first["id"]
    assert row["planned_shift"] == first["planned_shift"] == "2026-11-30/matin"
    monkeypatch.setattr("app.services.attendance.now",
                        lambda: datetime(2026, 11, 30, 7, 0, 30, tzinfo=timezone.utc))
    assert event(employee, finish_token, "FINISH", record_id=row["id"]).status_code == 409


@pytest.mark.parametrize("gap_minutes", [0, 15])
def test_split_sessions_show_planned_shift_variance_once(database, monkeypatch, gap_minutes):
    clock(monkeypatch, 7)
    employee, manager = client_for("marie"), client_for()
    first = event(employee, issue(manager), "START").json()["attendance"]
    clock(monkeypatch, 9)
    assert event(employee, issue(manager), "FINISH", record_id=first["id"]).status_code == 200
    clock(monkeypatch, 9, gap_minutes)
    second = event(employee, issue(manager), "START").json()["attendance"]
    assert second["anomalies"] == []
    open_rows = employee.get("/api/attendance").json()["records"]
    assert all(row["variance_minutes"] is None and row["anomalies"] == [] for row in open_rows)

    clock(monkeypatch, 11)
    finished = event(employee, issue(manager), "FINISH", record_id=second["id"]).json()["attendance"]
    assert finished["variance_minutes"] == -gap_minutes
    assert finished["anomalies"] == []
    last, first = employee.get("/api/attendance").json()["records"]
    assert (first["elapsed_minutes"], last["elapsed_minutes"]) == (120, 120 - gap_minutes)
    assert (first["variance_minutes"], last["variance_minutes"]) == (None, -gap_minutes)
    assert first["anomalies"] == last["anomalies"] == []


def test_changed_shift_settings_use_one_reference_for_session_review(database, monkeypatch):
    clock(monkeypatch, 7)
    employee, manager = client_for("marie"), client_for()
    first = event(employee, issue(manager), "START").json()["attendance"]
    clock(monkeypatch, 9)
    assert event(employee, issue(manager), "FINISH", record_id=first["id"]).status_code == 200

    monkeypatch.setattr(settings, "weekday_morning", time(10))
    second = event(employee, issue(manager), "START").json()["attendance"]
    assert second["planned_shift"] == first["planned_shift"] == "2026-11-30/matin"
    with database.begin() as db:
        assert db.get(Attendance, second["id"]).planned_end == datetime(2026, 11, 30, 13, tzinfo=timezone.utc)

    clock(monkeypatch, 12, 30)
    latest = manager.get("/api/attendance").json()["records"][0]
    assert latest["status"] == "incomplete"
    assert latest["anomalies"] == ["missing_finish"]
    assert latest["planned_start"] == first["planned_start"] == "2026-11-30T07:00:00+00:00"
    assert latest["planned_end"] == first["planned_end"] == "2026-11-30T11:00:00+00:00"
    assert second["planned_end"] == latest["planned_end"]

    corrected = manager.post(f"/api/attendance/{second['id']}/correct", json={
        "clock_in_at": "2026-11-30T09:00:00Z", "clock_out_at": "2026-11-30T12:30:00Z",
        "reason": "Vérification du départ",
    })
    assert corrected.status_code == 200, corrected.text
    record = corrected.json()["attendance"]
    assert record["planned_end"] == latest["planned_end"]
    assert record["variance_minutes"] == 90
    assert record["anomalies"] == ["late_departure"]


def test_unscheduled_qr_persists_during_approved_absence_and_finishes_next_day(database, monkeypatch):
    with database.begin() as db:
        db.add(Absence(scope="current", position=99, employee_id=3, date="2026-11-30",
                       type="Maladie", statut="Validée"))
    clock(monkeypatch, 22, 30)
    employee, manager = client_for("marie"), client_for()
    started = event(employee, issue(manager), "START")
    assert started.status_code == 200, started.text
    row = started.json()["attendance"]
    assert row["status"] == "clocked_in"
    assert row["planned_shift"] is None
    assert set(row["anomalies"]) == {"unscheduled", "approved_absence_conflict"}
    monkeypatch.setattr("app.services.attendance.now",
                        lambda: datetime(2026, 12, 1, 0, 30, tzinfo=timezone.utc))
    finished = event(employee, issue(manager), "FINISH", record_id=row["id"])
    assert finished.status_code == 200, finished.text
    assert finished.json()["attendance"]["day"] == "2026-11-30"
    assert finished.json()["attendance"]["elapsed_minutes"] == 120


def test_overnight_leave_conflict_uses_current_day_until_checkout(database, monkeypatch):
    monkeypatch.setattr(settings, "pharmacy_timezone", "Europe/Paris")
    with database.begin() as db:
        db.add(Absence(scope="current", position=99, employee_id=3, date="2026-12-01",
                       type="Maladie", statut="Validée"))
    clock(monkeypatch, 22, 30)
    employee, manager = client_for("marie"), client_for()
    started = event(employee, issue(manager), "START").json()["attendance"]
    assert "approved_absence_conflict" not in started["anomalies"]

    clock(monkeypatch, 23)
    open_row = employee.get("/api/attendance").json()["records"][0]
    assert "approved_absence_conflict" in open_row["anomalies"]

    finished = event(employee, issue(manager), "FINISH", record_id=started["id"]).json()["attendance"]
    assert "approved_absence_conflict" not in finished["anomalies"]


def test_qr_start_after_midnight_matches_an_ongoing_planned_shift(database, monkeypatch):
    monkeypatch.setattr(settings, "weekday_afternoon", time(22))
    monkeypatch.setattr("app.services.attendance.now",
                        lambda: datetime(2026, 12, 1, 0, tzinfo=timezone.utc))
    employee, manager = client_for("marie"), client_for()
    response = event(employee, issue(manager), "START")
    assert response.status_code == 200, response.text
    row = response.json()["attendance"]
    assert row["planned_shift"] == "2026-11-30/apres_midi"
    assert row["day"] == "2026-12-01"


def test_correction_keeps_original_qr_punches(database, monkeypatch):
    clock(monkeypatch, 7)
    employee, manager = client_for("marie"), client_for()
    row_id = event(employee, issue(manager), "START").json()["attendance"]["id"]
    clock(monkeypatch, 11)
    assert event(employee, issue(manager), "FINISH", record_id=row_id).status_code == 200
    result = manager.post(f"/api/attendance/{row_id}/correct", json={
        "clock_in_at": "2026-11-30T07:05:00Z", "clock_out_at": "2026-11-30T10:55:00Z",
        "reason": "Heures vérifiées",
    })
    assert result.status_code == 200, result.text
    rows = employee.get("/api/attendance").json()["records"]
    assert rows[0]["clock_in_at"] == "2026-11-30T07:05:00+00:00"
    assert rows[0]["clock_out_at"] == "2026-11-30T10:55:00+00:00"
    assert rows[0]["original_clock_in_at"] == "2026-11-30T07:00:00+00:00"
    assert rows[0]["original_clock_out_at"] == "2026-11-30T11:00:00+00:00"


def test_manager_manual_registration_requires_reason_and_rejects_overlap(database, monkeypatch):
    clock(monkeypatch, 11)
    employee, manager = client_for("marie"), client_for()
    path = "/api/attendance/manual"
    data = {"employee_id": 3, "clock_in_at": "2026-11-29T22:30:00Z",
            "clock_out_at": "2026-11-30T00:30:00Z", "reason": "  Registre papier  "}
    assert employee.post(path, json=data).status_code == 403
    assert manager.post(path, json={**data, "reason": " "}).status_code == 422
    assert manager.post(path, json={**data, "employee_id": 99999}).status_code == 404
    assert manager.post(path, json={**data, "clock_out_at": "2026-11-30T12:00:00Z"}).status_code == 422
    registered = manager.post(path, json=data)
    assert registered.status_code == 200, registered.text
    row = registered.json()["attendance"]
    assert row["day"] == "2026-11-29"
    assert row["elapsed_minutes"] == 120
    assert row["original_clock_in_at"] is None
    assert row["original_clock_out_at"] is None
    assert manager.post(path, json={**data, "clock_in_at": "2026-11-30T00:29:00Z"}).status_code == 409
    assert manager.post(path, json={**data, "clock_in_at": "2026-11-30T00:30:00Z",
                                    "clock_out_at": "2026-11-30T01:00:00Z"}).status_code == 200
    history = next(item["history"] for item in employee.get("/api/attendance").json()["records"]
                   if item["id"] == row["id"])
    assert history[0]["reason"] == "Registre papier"
    assert history[0]["actor_role"] == "manager"


def test_concurrent_overlapping_manual_sessions_are_serialized(database, monkeypatch):
    clock(monkeypatch, 11)
    data = {"employee_id": 3, "clock_in_at": "2026-11-30T08:00:00Z",
            "clock_out_at": "2026-11-30T09:00:00Z", "reason": "Registre papier"}
    with ThreadPoolExecutor(2) as pool:
        requests = list(pool.map(lambda _: client_for().post("/api/attendance/manual", json=data), range(2)))
    assert sorted(response.status_code for response in requests) == [200, 409]


def test_attendance_upgrade_preserves_legacy_rows_and_original_qr_audit(database):
    config = Config(str(BACKEND / "alembic.ini"))
    with database.begin() as db:
        config.attributes["connection"] = db.connection()
        command.downgrade(config, "0008")
        db.execute(text("""
            INSERT INTO attendance_records
                (id, employee_id, day, planned_shift, clock_in_at, clock_out_at, start_challenge, finish_challenge)
            VALUES (21, 3, '2026-11-30', '2026-11-30/matin', '2026-11-30 07:05Z', '2026-11-30 10:55Z', 'start', 'finish'),
                   (22, 3, '2026-11-30', NULL, NULL, NULL, NULL, NULL)
        """))
        db.execute(text("""
            INSERT INTO audit_events (timestamp, action, actor, details) VALUES
                (now(), 'attendance_start', '{}', json_build_object('attendance_id', 21, 'at', '2026-11-30T07:00:00+00:00')),
                (now(), 'attendance_finish', '{}', json_build_object('attendance_id', 21, 'at', '2026-11-30T11:00:00+00:00'))
        """))
        command.upgrade(config, "0009")
        rows = db.execute(text("""
            SELECT id, clock_in_at, clock_out_at, original_clock_in_at, original_clock_out_at,
                   start_challenge, finish_challenge
            FROM attendance_records ORDER BY id
        """)).all()
        assert rows == [
            (21, datetime(2026, 11, 30, 7, 5, tzinfo=timezone.utc), datetime(2026, 11, 30, 10, 55, tzinfo=timezone.utc),
             datetime(2026, 11, 30, 7, tzinfo=timezone.utc), datetime(2026, 11, 30, 11, tzinfo=timezone.utc),
             "start", "finish"),
            (22, None, None, None, None, None, None),
        ]
