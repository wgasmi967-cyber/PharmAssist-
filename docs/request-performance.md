# Request performance changes

Implemented and measured on 2026-12-14 against the existing Supabase connection.

## Implementation

- Ordinary repository reads no longer lock `application_state`. Business mutation entry points lock before reading mutation inputs; the lock remains held until transaction commit or rollback. Acquiring the lock clears stale repository snapshots and expires previously loaded ORM state. Repeated locking on the same repository/transaction is idempotent.
- Planning uses one ordered outer join, including empty slots and preserving assignment order. Employee and rule dependencies initialize only when used.
- Portal and notification handlers use focused queries instead of loading the entire prototype store or constructing the rules engine. Their response shapes and employee access checks are retained.
- `log_action()` appends an action to the pending store; business handlers explicitly save once. `save_store()` requires an already locked repository and compares its source snapshot: unchanged planning and absence collections are untouched; balances and notification/action rows are updated only when changed. Normal appends do not delete old history.
- Exchange list/options inspect pending requests without a lock. When expiration or invalidation is necessary, they acquire the write lock, reload current inputs, and apply the existing audited transitions. Decisions still revalidate under the lock.
- Attendance, closing, prepared actions, planning, leave, notification updates, and initial import use explicit mutation locking. REST and AI use the same services. Chat retains its existing transaction and rollback semantics.
- Frontend mutations refresh dependent query groups instead of invalidating every active query. The assistant refreshes conversation history and views affected by its successful business tools. Unrelated identity/account/provider queries remain cached.

No migration, endpoint URL change, response schema change, new dependency, or database configuration change is required.

## Logs

Uvicorn emits a line per request:

```text
request method=GET route=/portal status=200 duration_ms=... sql_count=... sql_ms=...
```

`duration_ms` includes request handling and transaction completion; `sql_ms` totals SQL execution time, including any database lock waits. Pool checkout/connection setup and transaction commit/rollback overhead are not SQL statement timings. SQL count is execution calls, including batches, rather than individual rows affected.

Logs use the route templates supplied by FastAPI (which may be relative to the included router), not concrete paths or query strings, and do not include SQL text, parameters, cookies, credentials, or employee details. Metrics are local to each request and propagate into the backend's worker threads. HTTP 500 failures are timed too.

## Supabase measurements

Initial measurements were single requests; the new measurements are medians of three sequential requests. Both use FastAPI's test client with a selected existing user in place of cookie authentication. They measure application/database work, not browser rendering or the complete production HTTP/authentication path. Connection/network conditions vary, so the comparisons are indicative rather than controlled benchmarks.

All new Supabase benchmark transactions were explicitly READ ONLY, with a statement timeout and rollback. Exchange GET was excluded because it can update lifecycle states. No live write benchmark or account/session provisioning was performed.

| Route | Initial seconds | New median seconds | Initial SQL calls | New SQL calls |
| --- | ---: | ---: | ---: | ---: |
| `/api/portal` | 7.632 | 1.352 | 42 | 7 |
| `/api/notifications` | 5.246 | 0.881 | 42 | 5 |
| `/api/absences` GET | 5.386 | 1.474 | 41 | 9 |
| `/api/employees` | 1.074 | 0.948 | 5 | 4 |
| `/api/auth/accounts` | 0.712 | 0.842 | 3 | 3 |
| `/api/auth/me` | 0.644 | 0.722 | 3 | 3 |
| `/api/chat/status` | 0.478 | 0.627 | 2 | 2 |
| `/api/chat/history` | 0.950 | 0.629 | 2 | 2 |

Portal and notifications requested concurrently returned HTTP 200 in 1.103 and 1.782 seconds, with 1.790 seconds total wall time. Portal latency fell approximately 82%, notifications 83%, and absence listing 73% relative to the initial samples. Small routes still reflect remote network overhead.

## Validation

Write/concurrency checks use the existing disposable-schema fixtures against a temporary local PostgreSQL 18 instance. They do not use the Supabase development database. The temporary cluster is inside `backend/.pytest_cache/performance_pg`.

New backend regression tests enforce the ten-query employee-read budget, absence save count and untouched planning, nonblocking reads while a writer holds the singleton lock, reloading stale state before writes, planning ordering/empty slots, and preservation of existing notification rows. New frontend tests verify affected-query refresh and isolation from unrelated identity/account/chat queries.

Final validation:

- Backend full suite: **107 passed, 3 failed**, with 31 passing subtests. The three failures below reproduce against the pre-optimization M04 modules.
- New backend performance tests: **7 passed**; timing-log assertions additionally validate emitted SQL counts.
- Frontend: **29 passed** across 10 test files, including four new query-refresh cases.
- Backend Ruff check, frontend type checking, ESLint, production build, and whitespace checks passed. The build retains its large-bundle warning.
- Backend full suite included the existing leave concurrency, exchange, QR/attendance, correction, monthly closing, and AI-confirmation tests. No effective-dated Core HR contract suite exists in this checkout.

Three existing failures were separately reproduced using pre-optimization modules loaded from `feat/m04-backend`, without checking out or changing branches:

- `test_unscheduled_open_session_is_not_flagged_as_missing_finish_before_24_hours`: observed `incomplete` instead of `clocked_in`.
- `test_legacy_start_uses_only_the_current_published_occurrence_as_deadline`: historical exceptions remain where the test expects an empty result.
- `PrototypeParity.test_agent_prompt_text_preserved`: assertion expects prompt version 3 while M04 uses version 4.

These are not introduced by the performance changes and remain unresolved in this performance task.

## Deployment and remaining limits

Restart the backend and rebuild/restart the frontend to load these changes. No Alembic command is needed for this change. Check the timing logs while opening employee pages and submitting ordinary business operations.

The shared lock still serializes writes. A chat turn that executes a write retains that lock until its transaction ends, including subsequent provider calls; read-only tools avoid it. Releasing it earlier would change the existing chat rollback contract. Planning changes still rebuild the changed planning scope, and expensive attendance/closing projections are not covered by the employee-read budget. Supabase network latency and frontend bundle size remain separate limitations; the production build reports a large-bundle warning.
