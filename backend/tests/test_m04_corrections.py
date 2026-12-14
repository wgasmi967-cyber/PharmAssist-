from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, time

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from app.core.config import settings
from app.db.create_user import create_user
from app.models.entities import Attendance, AuditEvent
from app.repositories.store import StoreRepository
from test_integration import client_for, database
from test_m04_timesheets import freeze, projection, session
from test_release01_attendance import event, issue

ATTENDANCE = "/api/attendance"
PROPOSALS = ATTENDANCE + "/correction-proposals"


def request_values(record_id, **changes):
    return {
        "record_id": record_id,
        "kind": "incorrect_times",
        "clock_in_at": "2026-11-30T07:05:00Z",
        "clock_out_at": "2026-11-30T10:55:00Z",
        "reason": "Heures du registre",
        **changes,
    }


def propose(employee, **values):
    response = employee.post(PROPOSALS, json=values)
    assert response.status_code == 200, response.text
    return response.json()["proposal"]


def decide(manager, proposal, decision="approve", reason="Registre vérifié"):
    return manager.post(f"{PROPOSALS}/{proposal['id']}/{decision}", json={"reason": reason})


def test_approval_reopens_record_and_preserves_qr_evidence(database, monkeypatch):
    freeze(monkeypatch, "2026-11-30T07:00")
    with database.begin() as db:
        create_user(db, "julie", "test-password-123", "employee", 5)
    employee, manager, colleague = client_for("marie"), client_for(), client_for("julie")
    row_id = event(employee, issue(manager), "START").json()["attendance"]["id"]
    freeze(monkeypatch, "2026-11-30T11:00")
    assert event(employee, issue(manager), "FINISH", record_id=row_id).status_code == 200
    assert manager.post(f"{ATTENDANCE}/{row_id}/validate").status_code == 200
    values = request_values(row_id)
    assert colleague.post(PROPOSALS, json=values).status_code == 404
    assert manager.post(PROPOSALS, json=values).status_code == 403
    assert employee.post(PROPOSALS, json={**values, "employee_id": 5}).status_code == 422
    proposal = propose(employee, **values)
    assert proposal["status"] == "pending"
    assert proposal["employee_id"] == 3
    assert employee.get(PROPOSALS).status_code == 403
    assert [item["id"] for item in employee.get(ATTENDANCE + "/correction-requests").json()["proposals"]] == [proposal["id"]]
    assert colleague.get(ATTENDANCE + "/correction-requests").json()["proposals"] == []
    assert employee.get(ATTENDANCE + "/correction-requests", params={"employee_id": 5}).status_code == 403
    assert decide(employee, proposal).status_code == 403
    assert decide(manager, proposal, reason=" ").status_code == 422
    assert employee.get(ATTENDANCE).json()["records"][0]["status"] == "validated"
    assert manager.get(PROPOSALS).json()["proposals"] == [proposal]

    response = decide(manager, proposal)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["proposal"]["status"] == "approved"
    assert result["proposal"]["decision_reason"] == "Registre vérifié"
    assert result["attendance"]["status"] == "pending_review"
    assert manager.get(PROPOSALS).json()["proposals"] == []
    assert decide(manager, proposal).status_code == 409
    assert decide(manager, proposal, "reject").status_code == 409
    row, = employee.get(ATTENDANCE).json()["records"]
    assert row["original_clock_in_at"] == "2026-11-30T07:00:00+00:00"
    assert row["original_clock_out_at"] == "2026-11-30T11:00:00+00:00"
    assert row["clock_in_at"] == "2026-11-30T07:05:00+00:00"
    assert row["clock_out_at"] == "2026-11-30T10:55:00+00:00"
    correction, = (item for item in row["history"] if item["action"] == "attendance_corrected")
    assert correction["proposal_id"] == proposal["id"]
    assert correction["before"] == {
        "clock_in_at": row["original_clock_in_at"],
        "clock_out_at": row["original_clock_out_at"],
    }
    assert correction["after"] == {
        "clock_in_at": row["clock_in_at"], "clock_out_at": row["clock_out_at"],
    }


def test_rejecting_obsolete_proposal_leaves_newer_work_unchanged(database, monkeypatch):
    freeze(monkeypatch, "2026-11-30T13:00")
    day = "2026-11-30"
    with database.begin() as db:
        row_id = session(db, 3, day, day + "T07:00", day + "T11:00")
    employee, manager = client_for("marie"), client_for()
    proposal = propose(employee, **request_values(row_id))
    for start in ["07:15", "07:00"]:
        correction = manager.post(f"{ATTENDANCE}/{row_id}/correct", json={
            "clock_in_at": f"{day}T{start}:00Z", "clock_out_at": day + "T11:00:00Z", "reason": "Autre registre",
        })
        assert correction.status_code == 200, correction.text
    assert decide(manager, proposal).status_code == 409
    assert manager.get(PROPOSALS).json()["proposals"] == [proposal]

    rejection = decide(manager, proposal, "reject", "Demande devenue obsolète")
    assert rejection.status_code == 200, rejection.text
    assert rejection.json()["proposal"]["status"] == "rejected"
    assert rejection.json()["proposal"]["decision_reason"] == "Demande devenue obsolète"
    assert manager.get(PROPOSALS).json()["proposals"] == []
    assert decide(manager, proposal, "reject").status_code == 409
    row, = employee.get(ATTENDANCE).json()["records"]
    assert row["clock_in_at"] == day + "T07:00:00+00:00"
    with database.begin() as db:
        decision, = db.scalars(select(AuditEvent).where(AuditEvent.action == "attendance_correction_rejected"))
        assert decision.details["proposal_id"] == proposal["id"]
        assert decision.actor["role"] == "manager"


def test_missing_finish_uses_existing_start_and_qr_finish_makes_proposal_stale(database, monkeypatch):
    freeze(monkeypatch, "2026-11-30T07:00")
    employee, manager = client_for("marie"), client_for()
    row_id = event(employee, issue(manager), "START").json()["attendance"]["id"]
    values = {"record_id": row_id, "kind": "missing_finish", "clock_out_at": "2026-11-30T09:00:00Z",
              "reason": "Départ signalé"}
    freeze(monkeypatch, "2026-11-30T10:00")
    assert employee.post(PROPOSALS, json=values).status_code == 409
    freeze(monkeypatch, "2026-11-30T11:15")
    wrong_start = employee.post(PROPOSALS, json={**values, "clock_in_at": "2026-11-30T07:01:00Z"})
    assert wrong_start.status_code == 422
    proposal = propose(employee, **values)
    assert proposal["clock_in_at"] == "2026-11-30T07:00:00+00:00"
    assert event(employee, issue(manager), "FINISH", record_id=row_id).status_code == 200
    assert decide(manager, proposal).status_code == 409
    row, = employee.get(ATTENDANCE).json()["records"]
    assert row["clock_out_at"] == row["original_clock_out_at"] == "2026-11-30T11:15:00+00:00"


def test_approve_missing_finish_preserves_qr_start(database, monkeypatch):
    freeze(monkeypatch, "2026-11-30T07:00")
    employee, manager = client_for("marie"), client_for()
    row_id = event(employee, issue(manager), "START").json()["attendance"]["id"]
    freeze(monkeypatch, "2026-11-30T11:15")
    proposal = propose(employee, record_id=row_id, kind="missing_finish",
                       clock_out_at="2026-11-30T10:42:00+00:00", reason="Départ signalé")
    result = decide(manager, proposal)
    assert result.status_code == 200, result.text
    row = result.json()["attendance"]
    assert row["clock_in_at"] == row["original_clock_in_at"] == "2026-11-30T07:00:00+00:00"
    assert row["clock_out_at"] == "2026-11-30T10:42:00+00:00"
    assert row["original_clock_out_at"] is None


def test_missing_start_in_legacy_report_keeps_report_and_records_actual_times(database, monkeypatch):
    freeze(monkeypatch, "2026-11-30T16:00")
    employee, manager = client_for("marie"), client_for()
    report = employee.post(ATTENDANCE + "/reports", json={"day": "2026-11-30", "reason": "Oubli"})
    row_id = report.json()["attendance"]["id"]
    proposal = propose(employee, **request_values(row_id, kind="missing_start"))
    result = decide(manager, proposal)
    assert result.status_code == 200, result.text
    row, = employee.get(ATTENDANCE).json()["records"]
    assert row["id"] == row_id
    assert row["original_clock_in_at"] is None and row["original_clock_out_at"] is None
    assert row["clock_in_at"] == "2026-11-30T07:05:00+00:00"
    assert "reported_discrepancy" not in row["anomalies"]
    assert "attendance_reported" in [item["action"] for item in row["history"]]


def test_missing_occurrence_approval_records_only_proposed_time_across_month_edge(database, monkeypatch):
    freeze(monkeypatch, "2026-12-01T09:00")
    monkeypatch.setattr(settings, "weekday_afternoon", time(22))
    with database.begin() as db:
        StoreRepository(db).write_planning("current", {"lundi": {"apres_midi": ["Marie Leroy"]}})
    employee, manager = client_for("marie"), client_for()
    target = {"day": "2026-11-30", "planned_shift": "apres_midi", "kind": "missing_start",
              "clock_in_at": "2026-11-30T23:30:00+01:00", "clock_out_at": "2026-12-01T01:15:00+01:00",
              "reason": "Pointage oublié"}
    assert employee.post(PROPOSALS, json={**target, "planned_shift": "matin"}).status_code == 422
    assert employee.post(PROPOSALS, json={**target, "clock_out_at": None}).status_code == 422
    assert employee.post(PROPOSALS, json={**target, "clock_out_at": "2026-12-01T01:15:00"}).status_code == 422
    assert employee.post(PROPOSALS, json={**target, "clock_out_at": "2026-12-02T01:15:00Z"}).status_code == 422
    assert employee.post(PROPOSALS, json={**target, "clock_out_at": "2026-11-30T20:00:00Z"}).status_code == 422
    assert employee.post(PROPOSALS, json={**target, "clock_in_at": "2026-11-30T12:00:00Z",
                                         "clock_out_at": "2026-11-30T13:00:00Z"}).status_code == 422
    assert employee.post(PROPOSALS, json={**target, "clock_in_at": "2026-11-29T23:30:00+01:00"}).status_code == 422
    assert employee.post(PROPOSALS, json={**target, "record_id": 999}).status_code == 422
    proposal = propose(employee, **target)
    assert proposal["record_id"] is None
    assert proposal["planned_shift"] == "2026-11-30/apres_midi"
    assert employee.get(ATTENDANCE).json()["records"] == []

    result = decide(manager, proposal)
    assert result.status_code == 200, result.text
    record = result.json()["attendance"]
    assert record["planned_shift"] == "2026-11-30/apres_midi"
    assert record["original_clock_in_at"] is None and record["original_clock_out_at"] is None
    assert record["elapsed_minutes"] == 105
    for month, seconds in [("2026-11-30", 1800), ("2026-12-01", 4500)]:
        rows = projection(employee, "timesheets", "month", month)["employees"]
        assert rows[0]["actual_seconds"] == seconds


def test_overnight_missing_occurrence_accepts_next_local_day_start(database, monkeypatch):
    freeze(monkeypatch, "2026-12-01T09:00")
    monkeypatch.setattr(settings, "weekday_afternoon", time(22))
    with database.begin() as db:
        StoreRepository(db).write_planning("current", {"lundi": {"apres_midi": ["Marie Leroy"]}})
    employee, manager = client_for("marie"), client_for()
    proposal = propose(employee, day="2026-11-30", planned_shift="apres_midi", kind="missing_start",
                       clock_in_at="2026-12-01T00:30:00+01:00", clock_out_at="2026-12-01T01:45:00+01:00",
                       reason="Arrivée après minuit")
    response = decide(manager, proposal)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["proposal"]["day"] == "2026-11-30"
    assert result["attendance"]["day"] == "2026-12-01"
    assert result["attendance"]["planned_shift"] == "2026-11-30/apres_midi"


def test_direct_missing_occurrence_and_changed_roster_make_proposal_stale(database, monkeypatch):
    freeze(monkeypatch, "2026-11-30T20:00")
    employee, manager = client_for("marie"), client_for()
    values = {"day": "2026-11-30", "planned_shift": "matin", "kind": "missing_start",
              "clock_in_at": "2026-11-30T08:00:00Z", "clock_out_at": "2026-11-30T10:00:00Z",
              "reason": "Registre"}
    assert employee.post(ATTENDANCE + "/corrections", json={**values, "employee_id": 3}).status_code == 403
    obsolete = propose(employee, **values)
    with database.begin() as db:
        StoreRepository(db).write_planning("current", {"lundi": {"matin": ["Julie Bernard"]}})
    assert decide(manager, obsolete).status_code == 409
    with database.begin() as db:
        StoreRepository(db).write_planning("current", {"lundi": {"matin": ["Marie Leroy"]}})
    current = propose(employee, **values)
    result = manager.post(ATTENDANCE + "/corrections", json={**values, "employee_id": 3})
    assert result.status_code == 200, result.text
    assert result.json()["attendance"]["planned_shift"] == "2026-11-30/matin"
    assert decide(manager, current).status_code == 409
    assert manager.post(ATTENDANCE + "/corrections", json={**values, "employee_id": 3}).status_code == 409
    assert len(employee.get(ATTENDANCE).json()["records"]) == 1


def test_approval_rechecks_overlap_after_new_attendance(database, monkeypatch):
    freeze(monkeypatch, "2026-11-30T20:00")
    day = "2026-11-30"
    with database.begin() as db:
        row_id = session(db, 3, day, day + "T07:00", day + "T09:00")
    employee, manager = client_for("marie"), client_for()
    values = request_values(row_id)
    proposal = propose(employee, **values)
    with database.begin() as db:
        session(db, 3, day, day + "T09:30", day + "T11:00")
    assert decide(manager, proposal).status_code == 409
    assert manager.post(f"{ATTENDANCE}/{row_id}/correct", json={
        key: values[key] for key in ("clock_in_at", "clock_out_at", "reason")
    }).status_code == 409
    assert employee.post(PROPOSALS, json=values).status_code == 409
    assert manager.get(PROPOSALS).json()["proposals"] == [proposal]
    with database.begin() as db:
        assert db.get(Attendance, row_id).clock_out_at.astimezone(UTC).hour == 9
        assert list(db.scalars(select(AuditEvent).where(AuditEvent.action == "attendance_corrected"))) == []


def test_same_occurrence_correction_invalidates_peer_review(database, monkeypatch):
    freeze(monkeypatch, "2026-11-30T20:00")
    day = "2026-11-30"
    with database.begin() as db:
        target = session(db, 3, day, day + "T07:00", day + "T08:00", shift=day + "/matin")
        sibling = session(db, 3, day, day + "T09:00", day + "T11:00", shift=day + "/matin", validated=True)
        separate = session(db, 3, day, day + "T14:00", day + "T17:00", shift=day + "/apres_midi", validated=True)
    employee, manager = client_for("marie"), client_for()
    proposal = propose(employee, **request_values(target, clock_out_at=day + "T08:15:00Z"))
    assert decide(manager, proposal).status_code == 200
    records = {row["id"]: row for row in employee.get(ATTENDANCE).json()["records"]}
    assert records[sibling]["status"] == "pending_review"
    assert records[separate]["status"] == "validated"


def test_competing_manager_decisions_apply_once(database, monkeypatch):
    freeze(monkeypatch, "2026-11-30T20:00")
    day = "2026-11-30"
    with database.begin() as db:
        row_id = session(db, 3, day, day + "T07:00", day + "T11:00")
    employee = client_for("marie")
    proposal = propose(employee, **request_values(row_id))
    with ThreadPoolExecutor(2) as pool:
        decisions = list(pool.map(lambda _: decide(client_for(), proposal).status_code, range(2)))
    assert sorted(decisions) == [200, 409]
    row, = employee.get(ATTENDANCE).json()["records"]
    assert sum(item["action"] == "attendance_corrected" for item in row["history"]) == 1


def test_failed_approval_audit_rolls_back_effective_times_and_decision(database, monkeypatch):
    freeze(monkeypatch, "2026-11-30T20:00")
    day = "2026-11-30"
    with database.begin() as db:
        row_id = session(db, 3, day, day + "T07:00", day + "T11:00", validated=True)
        db.execute(text("ALTER TABLE audit_events ADD CONSTRAINT reject_approval_audit "
                        "CHECK (action <> 'attendance_correction_approved')"))
    employee, manager = client_for("marie"), client_for()
    proposal = propose(employee, **request_values(row_id))

    with pytest.raises(IntegrityError, match="reject_approval_audit"):
        decide(manager, proposal)

    row, = employee.get(ATTENDANCE).json()["records"]
    assert row["status"] == "validated"
    assert row["clock_out_at"] == day + "T11:00:00+00:00"
    assert [entry["action"] for entry in row["history"]] == ["attendance_correction_submitted"]
    assert manager.get(PROPOSALS).json()["proposals"] == [proposal]
    with database.begin() as db:
        db.execute(text("ALTER TABLE audit_events DROP CONSTRAINT reject_approval_audit"))
    assert decide(manager, proposal).status_code == 200
