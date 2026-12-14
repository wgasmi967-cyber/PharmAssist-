"""Read-only timesheets and exceptions from effective attendance and dated planning."""
from collections import defaultdict
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import or_, select, tuple_

from app.core.config import settings
from app.models.entities import Attendance, Employee
from app.services import attendance
from app.services.shift_occurrences import local_date, week_start


def whole_seconds(start, end):
    delta = end.astimezone(UTC) - start.astimezone(UTC)
    return delta.days * 86_400 + delta.seconds


class LocalPeriod:
    def __init__(self, kind, day):
        self.kind = kind
        self.zone = ZoneInfo(settings.pharmacy_timezone)
        try:
            if kind == "month":
                self.first_day = day.replace(day=1)
                self.next_day = (self.first_day + timedelta(days=31)).replace(day=1)
            elif kind == "week":
                self.first_day = week_start(day)
                self.next_day = self.first_day + timedelta(days=7)
            else:
                self.first_day, self.next_day = day, day + timedelta(days=1)
            self.start = datetime.combine(self.first_day, time.min, self.zone).astimezone(UTC)
            self.end = datetime.combine(self.next_day, time.min, self.zone).astimezone(UTC)
        except OverflowError as exc:
            raise attendance.AttendanceError(422, "La période est hors des dates prises en charge.") from exc

    def includes(self, day):
        return self.first_day <= day < self.next_day

    def overlaps(self, start, end):
        if start is None or end is None:
            return False
        start, end = start.astimezone(UTC), end.astimezone(UTC)
        return max(start, self.start) < min(end, self.end)

    def seconds(self, start, end):
        if not self.overlaps(start, end):
            return 0
        # Round elapsed seconds from the same origin on both sides of each period boundary.
        return whole_seconds(start, min(self.end, end)) - whole_seconds(start, max(self.start, start))


class AttendanceProjection:
    def __init__(self, service, period, day, employee_id):
        self.service = service
        self.instant = attendance.now()
        today = local_date(self.instant)
        self.period = LocalPeriod(period, day or today)
        if service.role != "manager":
            service.require_employee()
            if employee_id not in (None, service.employee_id):
                raise attendance.AttendanceError(403, "Accès réservé à vos pointages.")
            employee_id = service.employee_id

        employees = select(Employee.id, Employee.nom).order_by(Employee.id)
        if employee_id is not None:
            employees = employees.where(Employee.id == employee_id)
        self.employees = dict(service.db.execute(employees).all())
        if employee_id is not None and not self.employees:
            raise attendance.AttendanceError(404, "Employé introuvable.")

        ids_by_name = {name: eid for eid, name in self.employees.items()}
        self.absences = defaultdict(list)
        for absence in service.approved_absence_rows():
            if absence["employe"] in ids_by_name:
                self.absences[ids_by_name[absence["employe"]]].append({
                    "date": absence["date"], "type": absence["type"],
                })
        self.absence_dates = {(self.employees[eid], item["date"])
                              for eid, items in self.absences.items() for item in items}
        planning = service.repo.planning("current")
        monday = week_start(today)
        self.published_week_start = (monday if planning and self.period.first_day < monday + timedelta(days=7)
                                     and self.period.next_day > monday else None)
        self.published = attendance.published_bounds(planning, today, self.employees)

        rows = self.read_rows()
        self.snapshots = attendance.planned_snapshots(rows)
        self.review = attendance.planned_review(rows, self.instant, self.published, self.snapshots)
        self.planned = self.review[0]
        self.sessions = defaultdict(list)
        for row in rows:
            if row.planned_shift and row.clock_in_at:
                self.sessions[row.employee_id, row.planned_shift].append(row)
        for sessions in self.sessions.values():
            sessions.sort(key=lambda row: (row.clock_in_at.astimezone(UTC), row.id))
        self.records = [row for row in rows if self.includes_record(row)]
        self.no_start = {(row.employee_id, row.planned_shift) for row in self.records if row.clock_in_at is None}
        self.statuses = {row.id: attendance.attendance_status(row, self.instant, self.record_bounds(row)[1])
                         for row in self.records}
        self.missing = {key for key in self.published if key not in self.sessions
                        and self.period.overlaps(*self.planned[key]) and self.planned[key][1] <= self.instant
                        and (self.employees[key[0]], key[1].split("/")[0]) not in self.absence_dates}

    def read_rows(self):
        start, end = self.period.start, self.period.end
        relevant = or_(
            (Attendance.clock_in_at < end) & or_(Attendance.clock_out_at > start, Attendance.clock_out_at.is_(None)),
            (Attendance.planned_start < end) & (Attendance.planned_end > start),
            Attendance.clock_in_at.is_(None) & (Attendance.day >= self.period.first_day)
            & (Attendance.day < self.period.next_day),
        )
        scoped = select(Attendance).where(Attendance.employee_id.in_(self.employees))
        rows = {row.id: row for row in self.service.db.scalars(scoped.where(relevant))}
        # A session outside the period can still carry the occurrence's canonical snapshot.
        keys = {key for key, bounds in self.published.items() if self.period.overlaps(*bounds)}
        keys.update((row.employee_id, row.planned_shift) for row in rows.values() if row.planned_shift)
        if keys:
            peers = scoped.where(tuple_(Attendance.employee_id, Attendance.planned_shift).in_(keys))
            rows.update({row.id: row for row in self.service.db.scalars(peers)})
        return sorted(rows.values(), key=lambda row: row.id)

    def record_bounds(self, row):
        key = row.employee_id, row.planned_shift
        return self.planned.get(key, (row.planned_start, row.planned_end))

    def includes_record(self, row):
        start, end = row.clock_in_at, row.clock_out_at
        if end:
            return self.period.overlaps(start, end)
        planned_start, planned_end = self.record_bounds(row)
        if not start:
            return self.period.includes(row.day) or self.period.overlaps(planned_start, planned_end)
        return (start < self.period.end and start <= self.instant and self.instant >= self.period.start
                and (not planned_end or planned_end > self.period.start or self.period.includes(row.day)))

    def header(self):
        return {"period": self.period.kind, "period_start": self.period.first_day,
                "period_end": self.period.next_day, "timezone": self.period.zone.key,
                "published_week_start": self.published_week_start}

    def planned_reference(self, has_snapshots):
        monday = self.published_week_start
        if monday is None:
            return "attendance_snapshots" if has_snapshots else "unavailable"
        if monday <= self.period.first_day and self.period.next_day <= monday + timedelta(days=7):
            return "current_published"
        return "partial_current_published"

    def comparisons(self):
        for key, sessions in self.sessions.items():
            start, end = self.planned[key]
            if start and end and end > start and all(row.clock_out_at for row in sessions):
                yield key, sessions, start, end

    def zero_plan_differences(self, rows, plans, published_days):
        unscheduled = [row for row in rows if row.planned_shift is None and row.clock_out_at]
        return [day.seconds(row.clock_in_at, row.clock_out_at)
                for day in published_days if not any(day.overlaps(*bounds) for bounds in plans)
                for row in unscheduled if day.overlaps(row.clock_in_at, row.clock_out_at)]

    def timesheets(self, include_decisions=True):
        records = defaultdict(list)
        snapshot_ids = defaultdict(set)
        for row in self.records:
            records[row.employee_id].append(row)
            snapshot = self.snapshots.get((row.employee_id, row.planned_shift))
            if snapshot is not None:
                snapshot_ids[row.employee_id].add(snapshot.id)
        plans, differences, missing = defaultdict(list), defaultdict(list), defaultdict(list)
        for key, (start, end) in self.planned.items():
            if self.period.overlaps(start, end):
                plans[key[0]].append((start, end))
                if key in self.snapshots:
                    snapshot_ids[key[0]].add(self.snapshots[key].id)
        for key, sessions, start, end in self.comparisons():
            if self.period.overlaps(start, end) or any(row.id in self.statuses for row in sessions):
                actual = sum(self.period.seconds(row.clock_in_at, row.clock_out_at) for row in sessions)
                differences[key[0]].append(actual - self.period.seconds(start, end))
        for key in self.missing:
            missing[key[0]].append(key)

        published_days = []
        if self.published_week_start is not None:
            for offset in range(7):
                day = self.published_week_start + timedelta(days=offset)
                if self.period.includes(day):
                    published_days.append(LocalPeriod("day", day))
        items = []
        for eid, name in self.employees.items():
            rows = records[eid]
            statuses = [self.statuses[row.id] for row in rows]
            reference = self.planned_reference(bool(snapshot_ids[eid]))
            deltas = differences[eid] + self.zero_plan_differences(rows, plans[eid], published_days)
            items.append({
                "employee_id": eid, "employee": name,
                "attendance_ids": sorted({row.id for row in rows} | snapshot_ids[eid]),
                "actual_seconds": sum(self.period.seconds(row.clock_in_at, row.clock_out_at) for row in rows),
                "planned_seconds": (sum(self.period.seconds(*bounds) for bounds in plans[eid])
                                    if reference != "unavailable" else None),
                "positive_difference_seconds": sum(max(0, delta) for delta in deltas) if deltas else None,
                "negative_difference_seconds": sum(max(0, -delta) for delta in deltas) if deltas else None,
                "pending_count": statuses.count("pending_review"), "open_count": statuses.count("clocked_in"),
                "incomplete_count": statuses.count("incomplete") + sum(key not in self.no_start for key in missing[eid]),
                "missing_shift_count": len(missing[eid]),
                "approved_absences": sorted((item for item in self.absences[eid]
                    if self.period.first_day.isoformat() <= item["date"] < self.period.next_day.isoformat()),
                    key=lambda item: item["date"]),
                "planned_reference": reference,
            })
        if include_decisions:
            from sqlalchemy import select
            from app.models.entities import AdditionalHoursDecision
            from app.services.attendance_management import additional_hours_view

            decisions = self.service.db.scalars(select(AdditionalHoursDecision).where(
                AdditionalHoursDecision.employee_id.in_(self.employees),
                AdditionalHoursDecision.day >= self.period.first_day,
                AdditionalHoursDecision.day < self.period.next_day,
                AdditionalHoursDecision.superseded_at.is_(None),
            ))
            by_employee = defaultdict(list)
            for decision in decisions:
                by_employee[decision.employee_id].append(additional_hours_view(self.service, decision))
            for item in items:
                item["additional_hours"] = by_employee[item["employee_id"]]
                item["approved_additional_seconds"] = sum(
                    decision["approved_seconds"] for decision in item["additional_hours"] if decision["current"])
        return {**self.header(), "employees": items}

    def exceptions(self):
        history = self.service.history_for(self.records)
        duration_reasons = {}
        for _, sessions, start, end in self.comparisons():
            elapsed = sum(whole_seconds(row.clock_in_at, row.clock_out_at) for row in sessions)
            planned = whole_seconds(start, end)
            if elapsed != planned:
                duration_reasons[sessions[-1].id] = (
                    "planned_duration_excess" if elapsed > planned else "planned_duration_shortfall"
                )

        items = []
        for row in self.records:
            view = self.service.view(row, self.instant, history.get(row.id, ()), include_history=False,
                                     approved_absences=self.absence_dates, shift_review=self.review,
                                     employee_name=self.employees[row.employee_id])
            reasons = view["anomalies"]
            if row.id in duration_reasons:
                reasons.append(duration_reasons[row.id])
            if reasons:
                start, end = self.record_bounds(row)
                items.append({"attendance_id": row.id, "reasons": reasons, **{key: view[key] for key in (
                    "employee_id", "employee", "day", "planned_shift", "status",
                )}, "planned_start": start, "planned_end": end})
        for eid, key in self.missing - self.no_start:
            start, end = self.planned[eid, key]
            items.append({"attendance_id": None, "employee_id": eid, "employee": self.employees[eid],
                          "day": key.split("/")[0], "planned_shift": key, "planned_start": start,
                          "planned_end": end, "status": "incomplete", "reasons": ["missing_start"]})
        items.sort(key=lambda item: (item["day"], item["employee_id"], item["planned_shift"] or "",
                                     item["attendance_id"] or 0))
        return {**self.header(), "exceptions": items}
