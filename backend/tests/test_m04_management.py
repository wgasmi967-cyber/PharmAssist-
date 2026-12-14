"""M04 manager decisions, monthly snapshots, and backend-bound AI actions.

Uses test_integration's disposable PostgreSQL schema. No development rows are touched.
"""

from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select

from app.db.create_user import create_user
from app.models.entities import AttendanceActionProposal, AttendanceMonthClose, AuditEvent, User
from app.repositories.store import StoreRepository
from app.services.dispatch import Dispatcher
from test_integration import client_for, database
from test_m04_timesheets import freeze, session


BASE = "/api/attendance"
DAY = "2026-11-30"
MONTH = "2026-11-01"


def test_unscheduled_open_session_is_not_flagged_as_missing_finish_before_24_hours(database, monkeypatch):
    with database.begin() as db:
        session(db, 3, DAY, DAY + "T08:00", None)
    manager = client_for()
    freeze(monkeypatch, DAY + "T12:00")
    current = manager.get(BASE + "/exceptions", params={"period": "day", "date": DAY}).json()["exceptions"]
    assert current[0]["status"] == "clocked_in"
    assert current[0]["reasons"] == ["unscheduled"]
    freeze(monkeypatch, "2026-12-01T08:01")
    overdue = manager.get(BASE + "/exceptions", params={"period": "day", "date": DAY}).json()["exceptions"]
    assert overdue[0]["status"] == "incomplete"
    assert overdue[0]["reasons"] == ["unscheduled", "missing_finish"]


def test_additional_hours_are_approved_partially_and_stale_after_review(database, monkeypatch):
    freeze(monkeypatch, "2026-11-30T14:00")
    with database.begin() as db:
        StoreRepository(db).write_planning("current", {"lundi": {"matin": ["Marie Leroy"]}})
        row_id = session(db, 3, DAY, DAY + "T07:00", DAY + "T12:00",
                         shift=DAY + "/matin", planned=(DAY + "T07:00", DAY + "T11:00"),
                         validated=True)
    manager, employee = client_for(), client_for("marie")
    decision = manager.post(BASE + "/additional-hours", json={
        "employee_id": 3, "day": DAY, "approved_seconds": 1800,
        "reason": "Registre vérifié, accord partiel",
    })
    assert decision.status_code == 200, decision.text
    assert decision.json()["decision"]["eligible_seconds"] == 3600
    assert decision.json()["decision"]["overtime_classification"] == "requires_policy_review"
    assert employee.post(BASE + "/additional-hours", json={
        "employee_id": 3, "day": DAY, "approved_seconds": 3600, "reason": "Sans autorisation",
    }).status_code == 403
    sheet = employee.get(BASE + "/timesheets", params={"period": "day", "date": DAY}).json()["employees"][0]
    assert sheet["approved_additional_seconds"] == 1800
    assert manager.post(f"{BASE}/{row_id}/reopen", json={"reason": "Révision du registre"}).status_code == 200
    history = employee.get(BASE + "/additional-hours").json()["decisions"]
    assert history[0]["current"] is False
    assert employee.get(BASE + "/timesheets", params={"period": "day", "date": DAY}).json()[
        "employees"][0]["approved_additional_seconds"] == 0


def test_month_close_is_versioned_and_blocks_ordinary_history_edits(database, monkeypatch):
    freeze(monkeypatch, "2026-12-07T12:00")
    with database.begin() as db:
        session(db, 3, DAY, DAY + "T07:00", DAY + "T11:00",
                shift=DAY + "/matin", planned=(DAY + "T07:00", DAY + "T11:00"), validated=True)
    manager, employee = client_for(), client_for("marie")
    status = manager.get(f"{BASE}/months/{MONTH}")
    assert status.status_code == 200, status.text
    ids = [item["employee_id"] for item in status.json()["employees"]]
    validation = manager.post(f"{BASE}/months/{MONTH}/validate", json={"employee_ids": ids})
    assert validation.status_code == 200, validation.text
    changed = manager.post(BASE + "/manual", json={
        "employee_id": 3, "clock_in_at": "2026-11-24T08:00:00Z",
        "clock_out_at": "2026-11-24T09:00:00Z", "reason": "Registre papier",
    })
    assert changed.status_code == 200, changed.text
    assert manager.post(f"{BASE}/{changed.json()['attendance']['id']}/validate").status_code == 200
    assert manager.post(f"{BASE}/months/{MONTH}/close").status_code == 409
    assert manager.post(f"{BASE}/months/{MONTH}/validate", json={"employee_ids": ids}).status_code == 200
    closed = manager.post(f"{BASE}/months/{MONTH}/close")
    assert closed.status_code == 200, closed.text
    assert closed.json()["version"] == 1
    original = manager.get(f"{BASE}/months/{MONTH}/finalized").json()
    own = employee.get(f"{BASE}/months/{MONTH}/finalized").json()
    assert [item["employee_id"] for item in own["employees"]] == [3]
    assert employee.get(f"{BASE}/months/{MONTH}/finalized", params={"employee_id": 5}).status_code == 403
    assert manager.post(BASE + "/manual", json={
        "employee_id": 3, "clock_in_at": "2026-11-25T08:00:00Z",
        "clock_out_at": "2026-11-25T09:00:00Z", "reason": "Registre papier",
    }).status_code == 409
    assert manager.post(f"{BASE}/months/{MONTH}/reopen", json={"reason": "Registre retrouvé"}).status_code == 200
    added = manager.post(BASE + "/manual", json={
        "employee_id": 3, "clock_in_at": "2026-11-25T08:00:00Z",
        "clock_out_at": "2026-11-25T09:00:00Z", "reason": "Registre papier",
    })
    assert added.status_code == 200, added.text
    new_id = added.json()["attendance"]["id"]
    assert manager.post(f"{BASE}/{new_id}/validate").status_code == 200
    assert manager.post(f"{BASE}/months/{MONTH}/validate", json={"employee_ids": ids}).status_code == 200
    assert manager.post(f"{BASE}/months/{MONTH}/close").json()["version"] == 2
    assert manager.get(f"{BASE}/months/{MONTH}/finalized", params={"version": 1}).json()["employees"] == original["employees"]
    with database.begin() as db:
        versions = list(db.scalars(select(AttendanceMonthClose).where(AttendanceMonthClose.month == date(2026, 11, 1))))
        assert sorted(row.version for row in versions) == [1, 2]


def test_ai_preparation_requires_same_manager_fresh_source_and_single_confirmation(database, monkeypatch):
    freeze(monkeypatch, "2026-11-30T14:00")
    with database.begin() as db:
        row_id = session(db, 3, DAY, DAY + "T07:00", DAY + "T11:00")
        create_user(db, "other-manager", "test-password-123", "manager")
    manager, other, employee = client_for(), client_for("other-manager"), client_for("marie")
    request = {"operation": "validate_records", "arguments": {"record_ids": [row_id]}}
    with database.begin() as db:
        manager_id = db.scalar(select(User.id).where(User.username == "manager"))
        db.info["actor"] = {"id": manager_id, "role": "manager", "source": "agent"}
        prepared = Dispatcher(StoreRepository(db).lock(), "manager").execute("prepare_attendance_action", request)
    action_id = prepared["action"]["id"]
    assert other.post(f"{BASE}/actions/{action_id}/confirm").status_code == 404
    assert employee.post(f"{BASE}/actions/{action_id}/confirm").status_code == 403
    assert manager.post(f"{BASE}/{row_id}/correct", json={
        "clock_in_at": DAY + "T07:05:00Z", "clock_out_at": DAY + "T11:00:00Z",
        "reason": "Registre vérifié",
    }).status_code == 200
    assert manager.post(f"{BASE}/actions/{action_id}/confirm").status_code == 409
    fresh = manager.post(BASE + "/actions", json=request)
    assert fresh.status_code == 200, fresh.text
    fresh_id = fresh.json()["action"]["id"]
    result = manager.post(f"{BASE}/actions/{fresh_id}/confirm")
    assert result.status_code == 200, result.text
    assert result.json()["action"]["result"]["validated_ids"] == [row_id]
    assert manager.post(f"{BASE}/actions/{fresh_id}/confirm").status_code == 409
    expiry = manager.post(BASE + "/actions", json={"operation": "reopen_month",
        "arguments": {"month": MONTH, "reason": "Contrôle"}})
    assert expiry.status_code == 409
    expiring = manager.post(BASE + "/actions", json={"operation": "validate_normal",
        "arguments": {"month": MONTH}})
    assert expiring.status_code == 200
    with database.begin() as db:
        db.get(AttendanceActionProposal, expiring.json()["action"]["id"]).expires_at = (
            datetime.now(timezone.utc) - timedelta(seconds=1))
    assert manager.post(f"{BASE}/actions/{expiring.json()['action']['id']}/confirm").status_code == 409
    with database.begin() as db:
        db.info["actor"] = {"id": db.scalar(select(User.id).where(User.username == "marie")),
                            "role": "employee", "source": "agent"}
        forbidden = Dispatcher(StoreRepository(db).lock(), "employee", "Marie Leroy", 3).execute_json(
            "prepare_attendance_action", request)
        assert "Accès réservé" in forbidden
    with database.begin() as db:
        assert db.get(AttendanceActionProposal, fresh_id).executed_at is not None
        events = list(db.scalars(select(AuditEvent).where(AuditEvent.action == "attendance_action_confirmed")))
        assert len(events) == 1
