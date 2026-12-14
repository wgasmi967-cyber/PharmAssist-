# M04 backend implementation

Status: backend and frontend code and tests written. Tests, build checks, Alembic migrations, and Supabase deployment were not executed in this continuation.

## Existing paths retained

- QR challenge and employee clock events remain in `AttendanceService`. Attendance identity comes from authenticated session. Open-session and challenge constraints remain in `attendance_records` and `attendance_qr_challenges`.
- Effective attendance intervals and immutable original QR timestamps remain in `attendance_records`. Corrections and their actor/reason history are in `audit_events`; employee requests use `attendance_correction_proposals`.
- Current planning and approved absence data come from `StoreRepository`. Dated planning snapshots on attendance rows support historical comparison where available.
- `AttendanceProjection` calculates day, week, and month results in integer seconds. It does not persist duplicate timesheet totals.

## Added backend flow

| API | Business handler | Data |
| --- | --- | --- |
| `GET /api/attendance/timesheets`, `/exceptions` | `AttendanceProjection` | Effective attendance, current planning, historical shift snapshots, approved absences, active additional-hours decisions |
| `GET/POST /api/attendance/correction-proposals`, approval/rejection routes, `GET /correction-requests` | `AttendanceService` | Requests, source snapshot, correction audit, original QR evidence |
| `GET/POST /api/attendance/additional-hours` | `list_additional_hours`, `decide_additional_hours` | `attendance_additional_hours` decision history |
| `GET /api/attendance/months/{month}` | `month_status` | Calculated employee issues and source revisions |
| `POST /api/attendance/months/{month}/validate-normal` | `validate_normal` | Existing attendance validation fields and audit |
| `POST /api/attendance/months/{month}/validate` | `validate_month` | `attendance_month_validations` with source hash |
| `POST /api/attendance/months/{month}/close` | `close_month` | Versioned totals, absences, decisions, and effective/original session intervals in `attendance_month_closings` |
| `POST /api/attendance/months/{month}/reopen` | `reopen_month` | Reopening reason and prior snapshot preserved |
| `GET /api/attendance/months/{month}/finalized` | `finalized_attendance` | Historical snapshot, employee access scoped to own row |
| `GET/POST /api/attendance/actions`, `POST /actions/{id}/confirm` | `prepare_action`, `confirm_action` | Bound ten-minute proposal in `attendance_action_proposals` |

Mutation service entry points acquire the existing `application_state` row lock before reading their inputs and retain it through the request transaction. Ordinary read dependencies do not acquire that lock. Normal writes to a closed local calendar month return HTTP 409 until that month is reopened. Month validation compares source hashes; changed attendance, relevant planning, absence, or additional-hours decisions require revalidation. Closing writes a new immutable result version in the same transaction as its audit entry. Old snapshot versions remain available after reopening.

## Agent

Existing `Dispatcher` and agent loop now expose attendance timesheets, exceptions, correction requests, additional-hours decisions, and monthly status. `prepare_attendance_action` validates and stores a proposed write but does not execute it. Manager confirmation uses the authenticated REST endpoint. Backend checks user binding, exact saved operation and arguments, expiry, single use, current source revision, role, and business rules before executing through the same attendance services. The LLM cannot call a confirmation tool. Agent provider failure does not affect REST attendance operations.

Supported prepared writes: record correction, missing scheduled occurrence correction, explicit record validation, bulk normal validation, correction approval/rejection, additional-hours decision, monthly validation, close, reopen.

## Persistence

- `0011_additional_hours.py`: reviewable positive planned-time differences and decision history. `approved_seconds` may be partial or zero. No statutory overtime classification or pay calculation is made.
- `0012_attendance_closing.py`: monthly employee validation revisions and versioned closing snapshots.
- `0013_attendance_actions.py`: short-lived manager-bound prepared AI actions.

These are ordinary PostgreSQL Alembic migrations for the configured Supabase PostgreSQL database. They have not been applied to Supabase by this work.

## Known source limitations

- This checkout has no effective-dated M01 contract tables or service. Contractual reference is explicitly `unavailable`; historical contract hours, hire/departure proration, and contract-change invalidation cannot be derived safely here.
- Planning persistence holds only current/reference weekly schedules. Historical planned time is available only where an attendance row captured shift bounds. An old missing shift without an attendance snapshot cannot be reconstructed.
- Approved absences are read from existing current-scope absence records. No new leave balance or document feature is introduced.
- Additional hours are an administrative review of positive measured-versus-planned differences. Tunisian legal overtime rules and payroll rates are not encoded.
- Pharmacy local day boundaries use `PHARMACY_TIMEZONE`. The current settings default remains `Europe/Paris`; deployment must set the actual pharmacy timezone, for example `Africa/Tunis` if applicable.
- Snapshot versions are preserved. Integration with a future finalized payroll period is not implemented because M06 is absent.

## Frontend implementation

- `Attendance.tsx` keeps QR flow and presents manager tabs for QR, follow-up, timesheets, and monthly closing. Follow-up uses calculated exceptions, including missing expected shifts without attendance rows, current presence, normal/unusual filters, manager manual registration, correction requests, individual review, and bulk normal validation. Employee view provides QR, own history, reports, correction requests, and request status.
- `Timesheets.tsx` uses daily/weekly/monthly projections. It displays actual and planned seconds, differences, approved absences, contributing records, decision history, and a daily partial additional-hours form. Contractual duration is shown as unavailable because the backend has no effective-dated M01 source.
- `MonthlyClose.tsx` shows employee review blockers, selection and validation, closing, reopening with reason, and historical snapshot versions.
- Existing `Chat.tsx` shows backend-prepared attendance actions with their exact saved arguments. A distinct confirmation button calls `/attendance/actions/{id}/confirm` and shows the actual backend result. Contextual attendance link pre-fills an analysis request in the existing assistant.
- Browser `datetime-local` forms interpret entered time in the device's local timezone and send an ISO timestamp with offset normalized to UTC. The device timezone should match the pharmacy when entering attendance manually.

Frontend tests for review, timesheets, closing, employee correction requests, QR continuity, and AI confirmation were written but not executed in this continuation.
