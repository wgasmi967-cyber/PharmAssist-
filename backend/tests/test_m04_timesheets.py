from datetime import date, datetime, time, timezone

import pytest
from sqlalchemy import event

from app.core.config import settings
from app.models.entities import Absence, Attendance
from app.repositories.store import StoreRepository
from test_integration import client_for, database


def utc(value):
    return datetime.fromisoformat(value).replace(tzinfo=timezone.utc)


def freeze(monkeypatch, value):
    monkeypatch.setattr(settings, "pharmacy_timezone", "Europe/Paris")
    monkeypatch.setattr("app.services.attendance.now", lambda: utc(value))


def session(db, employee, day, start, end, *, shift=None, planned=None, validated=False):
    row = Attendance(employee_id=employee, day=date.fromisoformat(day), planned_shift=shift,
                     planned_start=utc(planned[0]) if planned else None,
                     planned_end=utc(planned[1]) if planned else None,
                     clock_in_at=utc(start) if start else None, clock_out_at=utc(end) if end else None,
                     validated_at=utc(end) if validated else None)
    db.add(row)
    db.flush()
    return row.id


def projection(client, endpoint, period, day, employee_id=None):
    params = {"period": period, "date": day}
    if employee_id is not None:
        params["employee_id"] = employee_id
    response = client.get(f"/api/attendance/{endpoint}", params=params)
    assert response.status_code == 200, response.text
    return response.json()


def test_split_sessions_compare_each_shift_once_and_keep_both_variance_directions(database, monkeypatch):
    freeze(monkeypatch, "2026-11-30T18:00")
    day = "2026-11-30"
    with database.begin() as db:
        StoreRepository(db).write_planning("current", {"lundi": {
            "matin": ["Marie Leroy"], "apres_midi": ["Marie Leroy", "Julie Bernard"],
        }})
        first = session(db, 3, day, day + "T07:00", day + "T09:00", shift=day + "/matin",
                        planned=(day + "T07:00", day + "T11:00"), validated=True)
        second = session(db, 3, day, day + "T09:15", day + "T11:00", shift=day + "/matin",
                         planned=(day + "T08:00", day + "T12:00"))
        third = session(db, 3, day, day + "T13:00", day + "T17:05", shift=day + "/apres_midi",
                        planned=(day + "T13:00", day + "T17:00"))
        normal = session(db, 5, day, day + "T13:00", day + "T17:00", shift=day + "/apres_midi",
                         planned=(day + "T13:00", day + "T17:00"))

    manager = client_for()
    result = projection(manager, "timesheets", "day", day, 3)
    assert result["period_start"] == day
    assert result["period_end"] == "2026-12-01"
    row, = result["employees"]
    assert row["attendance_ids"] == [first, second, third]
    assert row["actual_seconds"] == 28_200
    assert row["planned_seconds"] == 28_800
    assert row["positive_difference_seconds"] == 300
    assert row["negative_difference_seconds"] == 900
    assert row["pending_count"] == 2
    assert row["incomplete_count"] == 0
    assert row["planned_reference"] == "current_published"
    assert row["contractual_reference"] == "unavailable"

    exceptions = projection(manager, "exceptions", "day", day)["exceptions"]
    assert {item["attendance_id"]: item["reasons"] for item in exceptions} == {
        second: ["planned_duration_shortfall"], third: ["late_departure", "planned_duration_excess"],
    }
    assert {item["id"] for item in manager.get("/api/attendance").json()["records"]} == {
        first, second, third, normal,
    }


def test_historical_overnight_snapshot_splits_at_local_month_boundary(database, monkeypatch):
    freeze(monkeypatch, "2026-12-07T12:00")
    with database.begin() as db:
        worked = session(db, 3, "2026-11-30", "2026-11-30T22:30", "2026-12-01T00:30",
                         shift="2026-11-30/apres_midi", planned=("2026-11-30T22:00", "2026-12-01T02:00"))
    employee = client_for("marie")
    november = projection(employee, "timesheets", "month", "2026-11-12")
    assert (november["period_start"], november["period_end"]) == ("2026-11-01", "2026-12-01")
    assert november["employees"][0]["planned_reference"] == "attendance_snapshots"
    december = projection(employee, "timesheets", "day", "2026-12-01")
    for result, actual, planned, shortfall in [(november, 1800, 3600, 1800), (december, 5400, 10_800, 5400)]:
        row, = result["employees"]
        assert row["attendance_ids"] == [worked]
        assert (row["actual_seconds"], row["planned_seconds"], row["negative_difference_seconds"]) == (
            actual, planned, shortfall,
        )
    historical = projection(employee, "timesheets", "week", "2026-11-25")["employees"][0]
    assert historical["planned_reference"] == "unavailable"
    assert historical["planned_seconds"] is None
    assert historical["negative_difference_seconds"] is None
    assert historical["missing_shift_count"] == 0


def test_historical_work_after_midnight_can_be_compared_to_its_previous_day_plan(database, monkeypatch):
    freeze(monkeypatch, "2026-12-08T12:00")
    with database.begin() as db:
        worked = session(db, 3, "2026-11-30", "2026-11-30T18:00", "2026-12-01T00:00",
                         shift="2026-11-30/apres_midi", planned=("2026-11-30T18:00", "2026-11-30T22:00"))
    employee = client_for("marie")
    row, = projection(employee, "timesheets", "day", "2026-12-01")["employees"]
    assert row["attendance_ids"] == [worked]
    assert row["planned_reference"] == "attendance_snapshots"
    assert (row["actual_seconds"], row["planned_seconds"], row["positive_difference_seconds"]) == (3600, 0, 3600)


def test_current_overnight_missing_shift_with_legacy_report_has_one_exception(database, monkeypatch):
    freeze(monkeypatch, "2026-12-03T10:00")
    monkeypatch.setattr(settings, "weekday_afternoon", time(22))
    with database.begin() as db:
        StoreRepository(db).write_planning("current", {"lundi": {"apres_midi": ["Marie Leroy"]}})
        report = session(db, 3, "2026-11-30", None, None, shift="2026-11-30/apres_midi")
    employee = client_for("marie")
    row, = projection(employee, "timesheets", "day", "2026-12-01")["employees"]
    assert row["attendance_ids"] == [report]
    assert row["incomplete_count"] == row["missing_shift_count"] == 1
    item, = projection(employee, "exceptions", "day", "2026-12-01")["exceptions"]
    assert item["attendance_id"] == report
    assert item["reasons"] == ["missing_start"]
    assert item["planned_end"] == "2026-12-01T01:00:00Z"


def test_legacy_start_uses_only_the_current_published_occurrence_as_deadline(database, monkeypatch):
    day = "2026-11-30"
    freeze(monkeypatch, day + "T19:00")
    with database.begin() as db:
        StoreRepository(db).write_planning("current", {"lundi": {"matin": ["Marie Leroy"]}})
        opened = session(db, 3, day, day + "T07:00", None, shift=day + "/matin")
    employee = client_for("marie")
    row, = projection(employee, "timesheets", "day", day)["employees"]
    assert row["attendance_ids"] == [opened]
    assert (row["actual_seconds"], row["open_count"], row["incomplete_count"]) == (0, 0, 1)
    item, = projection(employee, "exceptions", "day", day)["exceptions"]
    assert item["status"] == "incomplete"
    assert item["reasons"] == ["missing_finish"]
    assert item["planned_end"] == day + "T11:00:00Z"
    row, = employee.get("/api/attendance").json()["records"]
    assert row["status"] == "incomplete"
    assert row["anomalies"] == ["missing_finish"]

    freeze(monkeypatch, "2026-12-07T19:00")
    assert projection(employee, "exceptions", "day", day)["exceptions"] == []
    row, = projection(employee, "timesheets", "day", day)["employees"]
    assert row["planned_reference"] == "unavailable"
    assert row["incomplete_count"] == 1


def test_unscheduled_work_on_a_published_zero_plan_day_has_known_positive_difference(database, monkeypatch):
    freeze(monkeypatch, "2026-12-02T19:00")
    day = "2026-12-01"
    historical_day = "2026-11-24"
    with database.begin() as db:
        StoreRepository(db).write_planning("current", {"mardi": {"matin": ["Julie Bernard"]}})
        session(db, 3, day, day + "T07:00", day + "T08:00")
        session(db, 3, historical_day, historical_day + "T07:00", historical_day + "T08:00")
    employee = client_for("marie")
    for period in ["day", "week", "month"]:
        row, = projection(employee, "timesheets", period, day)["employees"]
        assert row["actual_seconds"] == 3600
        assert row["planned_seconds"] == 0
        assert row["positive_difference_seconds"] == 3600
        assert row["negative_difference_seconds"] == 0
    row, = projection(employee, "timesheets", "month", historical_day)["employees"]
    assert row["actual_seconds"] == 3600
    assert row["positive_difference_seconds"] is None


def test_monthly_exceptions_reuse_employee_names_without_per_record_lookup(database, monkeypatch):
    day = "2026-11-30"
    freeze(monkeypatch, "2026-12-08T19:00")
    with database.begin() as db:
        for employee_id in (3, 5):
            session(db, employee_id, day, day + "T07:00", day + "T08:00")
            session(db, employee_id, day, day + "T09:00", day + "T10:00")
    manager = client_for()
    statements = []

    def capture(_connection, _cursor, statement, _parameters, _context, _executemany):
        statements.append(" ".join(statement.lower().split()))

    bind = database.kw["bind"]
    event.listen(bind, "before_cursor_execute", capture)
    try:
        results = projection(manager, "exceptions", "month", day)["exceptions"]
    finally:
        event.remove(bind, "before_cursor_execute", capture)
    assert [item["employee"] for item in results] == ["Marie Leroy"] * 2 + ["Julie Bernard"] * 2
    assert not [query for query in statements if "from employees where employees.id =" in query]


@pytest.mark.parametrize(("start", "end", "day", "first_seconds", "second_seconds", "period"), [
    ("2026-10-24T21:30", "2026-10-25T01:30", "2026-10-24", 1800, 12_600, "day"),
    ("2026-10-25T22:29:59.800", "2026-10-25T23:30", "2026-10-25", 1800, 1800, "week"),
])
def test_utc_elapsed_seconds_across_dst_and_local_week_boundary(
    database, monkeypatch, start, end, day, first_seconds, second_seconds, period,
):
    freeze(monkeypatch, "2026-11-10T12:00")
    with database.begin() as db:
        worked = session(db, 3, day, start, end)
    employee = client_for("marie")
    first = projection(employee, "timesheets", period, day)["employees"][0]
    second_day = "2026-10-25" if period == "day" else "2026-10-26"
    second = projection(employee, "timesheets", period, second_day)["employees"][0]
    assert first["attendance_ids"] == second["attendance_ids"] == [worked]
    assert (first["actual_seconds"], second["actual_seconds"]) == (first_seconds, second_seconds)
    assert first["planned_seconds"] is second["planned_seconds"] is None


def test_due_missing_attendance_and_approved_leave_are_distinct_from_open_presence(database, monkeypatch):
    day = "2026-11-30"
    freeze(monkeypatch, day + "T10:00")
    with database.begin() as db:
        StoreRepository(db).write_planning("current", {
            "lundi": {"matin": ["Marie Leroy", "Julie Bernard"], "apres_midi": ["Julie Bernard"]},
            "mardi": {"matin": ["Julie Bernard"]},
        })
        opened = session(db, 3, day, day + "T07:05", None, shift=day + "/matin",
                         planned=(day + "T07:00", day + "T11:00"))
        db.add_all([
            Absence(scope="current", position=98, employee_id=3, date=day, type="Maladie", statut="Validée"),
            Absence(scope="current", position=99, employee_id=5, date="2026-12-01", type="Maladie", statut="Validée"),
        ])

    manager, employee = client_for(), client_for("marie")
    response = employee.post("/api/attendance/reports", json={"record_id": opened, "reason": "Revoir arrivée"})
    assert response.status_code == 200, response.text
    result = projection(manager, "timesheets", "week", day)
    assert result["period_end"] == "2026-12-07"
    staff = {row["employee_id"]: row for row in result["employees"]}
    assert staff[3]["actual_seconds"] == 0
    assert staff[3]["open_count"] == 1
    assert staff[3]["incomplete_count"] == staff[5]["missing_shift_count"] == 0
    items = projection(manager, "exceptions", "week", day)["exceptions"]
    item, = items
    assert item["status"] == "clocked_in"
    assert item["reasons"] == ["late_arrival", "approved_absence_conflict", "reported_discrepancy"]

    freeze(monkeypatch, "2026-12-02T10:00")
    items = projection(manager, "exceptions", "week", day)["exceptions"]
    assert [item["reasons"] for item in items if item["attendance_id"] is None] == [
        ["missing_start"], ["missing_start"],
    ]
    assert {item["planned_shift"] for item in items if item["attendance_id"] is None} == {
        day + "/matin", day + "/apres_midi",
    }
    overdue = next(item for item in items if item["attendance_id"] == opened)
    assert overdue["status"] == "incomplete"
    assert overdue["reasons"] == [
        "missing_finish", "late_arrival", "approved_absence_conflict", "reported_discrepancy",
    ]
    row, = projection(manager, "timesheets", "week", day, 5)["employees"]
    assert row["approved_absences"] == [{"date": "2026-12-01", "type": "Maladie"}]
    assert row["incomplete_count"] == row["missing_shift_count"] == 2
    assert row["negative_difference_seconds"] is None


def test_attendance_projections_enforce_employee_scope(database, monkeypatch):
    day = "2026-11-30"
    freeze(monkeypatch, day + "T18:00")
    with database.begin() as db:
        own = session(db, 3, day, day + "T08:00", day + "T09:00")
        other = session(db, 5, day, day + "T08:00", day + "T09:00")
    manager, employee = client_for(), client_for("marie")
    for endpoint in ["timesheets", "exceptions"]:
        params = {"period": "day", "date": day, "employee_id": 5}
        assert employee.get(f"/api/attendance/{endpoint}", params=params).status_code == 403
        assert manager.get(f"/api/attendance/{endpoint}", params={**params, "employee_id": 99999}).status_code == 404
    row, = projection(employee, "timesheets", "day", day)["employees"]
    assert row["employee_id"] == 3
    assert row["attendance_ids"] == [own]
    items = projection(employee, "exceptions", "day", day)["exceptions"]
    assert [item["attendance_id"] for item in items if item["attendance_id"] is not None] == [own]
    items = projection(manager, "exceptions", "day", day)["exceptions"]
    assert {item["attendance_id"] for item in items if item["attendance_id"] is not None} == {own, other}
