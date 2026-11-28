# Release 01 workforce management

FR-09 / UC-08 uses the existing published weekly planning. The pharmacy’s time
zone assigns its Monday–Saturday slots to dates in the current week. Since the
original planner has no dated publication or per-slot times, configure local
starts with `PHARMACY_TIMEZONE`, `WEEKDAY_MORNING`, `WEEKDAY_AFTERNOON`,
`SATURDAY_MORNING` and `SATURDAY_AFTERNOON`. Defaults are Paris time, weekday
08:00 and 14:00, and Saturday 09:00 and 14:00. Slot durations are the four hours
already used by the engine. These start defaults are deployment settings.

An employee can offer their own future slot for a different colleague’s future
slot. The colleague must have an employee account. Creation and decisions
evaluate availability, existing assignments, approved absences, PDE coverage,
weekly hours, the declared daily ceiling and the Sunday rest rule. The current
planner has no historical published weeks or separate continuous rest interval.
The existing percentage coverage metric is a reference value.

One active request can reserve each dated slot, including when the same slot
appears on the other side of a request. The existing application-state lock
serializes reservation checks and the approval transaction with planning writes.
Roster/time changes and newly invalid planning close affected requests. Expiry
occurs at the first start and is processed on the next exchange or planning
operation. The recipient accepts or declines, the requester can cancel either
pending state, and only managers can approve or reject after acceptance.
Acceptance updates the manager’s navigation badge and review queue. Approval rechecks and writes both
assignments, decision, audit and notifications in the same transaction.
Notifications are visible after commit. Terminal records retain their history.

FR-10 / UC-09 uses the manager’s rotating QR display. The QR opens the employee’s
attendance page with a fragment token. The backend stores a hash scoped to the
single pharmacy for 45 seconds. The display refreshes every 30 seconds. Employee
identity comes from the authenticated session. START matches a currently assigned
slot from one hour before its start up to its end. FINISH closes the identified
open record using a fresh QR. Different employees can use the same display code.
Per-employee replay, one record per scheduled occurrence, and one open record
per employee are guarded by state checks and database constraints. A live QR
can be shared, so it establishes access to a recent challenge.

The application records timezone-aware actual timestamps and retains the
original planned interval. Arrival and departure discrepancies, missing
departures and employee reports are visible in manager review. Employees can
report failed or missing scans and unscheduled work without supplying invented
timestamps. Managers enter correction times with a reason and can validate
complete records. Correction fields use UTC to disambiguate clock changes.
A validated record must be reopened with a reason before correction.
The audit keeps before/after values, actor and time. Duration and
variance use elapsed UTC time, including across midnight or clock changes.
Attendance data is separate from the schedule and compensation.

Run `alembic upgrade head` from `backend` with the deployment database configured.
New tables are added by `0003_shift_exchanges` and `0004_attendance`. The Compose
startup command applies both. Deploy the frontend and backend together so the QR
URL resolves to the configured origin. Serve production over HTTPS and configure
`COOKIE_SECURE=true`. Keep `ALLOWED_ORIGIN` reachable by employee phones.

For PostgreSQL workflow tests set `TEST_DATABASE_URL` to a dedicated test
database, then run `python -m pytest -q` from `backend`. The fixtures create
and drop isolated schemas. Run `npm test`, `npm run lint` and `npm run build`
from `frontend`.

Verification on 2026-11-28 covered PostgreSQL migration from revision 0002,
concurrent submissions and approvals, swap rollback, QR scope and replay checks,
employee isolation, audit history and elapsed time across a daylight-saving
change. Chrome exercised request, acceptance, approval, QR link, attendance,
validation and reopening against disposable PostgreSQL. The browser check
opened the scan URL directly. A phone-camera scan and Docker startup were not
tested on this workstation.
