# PharmAssist Baseline V1.0 Audit

**Audit date:** 2026-11-26  
**Scope:** Current application in `Pharm_assit`, including project instructions,
source, tests, migrations, frontend, Docker/CI and project documentation. The
preserved `Pharma_ai` prototype was treated as the migration reference; its ten
recorded source hashes are unchanged. This is a source-and-test audit, not a
penetration test, legal opinion or production certification.

## Executive assessment

**Baseline V1.0 is a functional single-pharmacy prototype, not yet a safe
production HR/compliance system.** The application has real authentication,
role/employee authorization, transactional relational persistence, core leave
and planning handlers, native LLM tool calls, a React UI, and Docker/CI
definitions. Core deterministic services and tool boundaries have focused unit
coverage.

Two conditions block a production release:

1. **AI mutations execute directly from model tool calls.** Authorization checks
   role and arguments, but there is no server-enforced user confirmation of the
   exact pending write. The architecture documentation acknowledges this gap.
2. **The PostgreSQL/API integration suite did not execute in this audit
   environment.** It skipped because `TEST_DATABASE_URL` was unset. CI is
   configured to require a dedicated database, but no CI run result was
   available to verify.

Additional release decisions are needed around the limited and baseline-backed
compliance score, static dashboard data, missing employee/contract maintenance,
and absence/planning consistency. No new legal rules should be added until
verified requirements are supplied.

### Verification performed

| Check | Result |
|---|---|
| Backend `pytest -q --cov=app` | **34 passed, 1 skipped, 31 subtests passed** |
| Total backend application line coverage | **55%** (1,391 statements; 623 missed). The database integration module was skipped. |
| Services, dispatcher and tool-schema line coverage | **94%** (285 statements; 18 missed) |
| Backend Ruff (`ruff check app tests`) | Passed |
| Frontend Vitest | **8 passed** across 4 files |
| Frontend ESLint | Passed |
| Frontend typecheck and production build | Passed; Vite reported a **1,021 kB** minified JS chunk (296.93 kB gzip), above its 500 kB warning threshold |
| `scripts/verify_source.py` | **10** prototype hashes unchanged; **55** Python files parsed; JSON manifests/seed parsed |
| PostgreSQL/API integration and Playwright E2E | Not run locally: no dedicated `TEST_DATABASE_URL` |
| Live OpenRouter/Hugging Face and Docker/Compose | Not verified in this audit |
| Current dependency vulnerability scan or external security test | Not run |

Coverage is line coverage, not branch coverage. CI runs tests but does not
currently print or gate on a coverage percentage.

## Functional baseline status

| Area | Implemented and verified in source | Partial, missing or inconsistent | Test evidence |
|---|---|---|---|
| **FR-01 Authentication and authorization** | Password hashing, opaque expiring database sessions, HttpOnly cookie, manager guard, employee identity from the authenticated account, request-origin/header checks, and employee tool restrictions. | Provisioning is CLI-only; no in-app account lifecycle, password recovery/change, or broad revocation. Login throttling exists at Nginx, not in the application. Model writes still lack a separate confirmation control (P0-01). | Backend integration tests cover login, identity, logout and role checks, but were skipped locally. |
| **FR-02 Employee and contract management** | Manager can read the seeded roster and baseline role, qualification, availability, hours and balance. | No employee CRUD or contract editing; there is no contract history/effective date. Current and baseline balances are intentionally different. See P1-03. | Read endpoint is in the skipped PostgreSQL suite; UI has no editing workflow. |
| **FR-03 Planning management** | Read planning; preview/generate, modify, save/apply reference through validated agent tools; critical last-PDE guard. | Planning screen is read-only; manager changes depend on the LLM. Approved absences assign a replacement field but do not alter planning assignments. See P1-04. | Service/tool unit and parity tests cover core behavior; DB/API integration was skipped. |
| **FR-04 Absence management** | Employee can submit a one-day request; manager can approve/reject; paid leave balance is deducted on approval; duplicate and already-approved cases are handled; notifications are sent. | No multi-day request, cancellation, or reason field in the manager rejection UI. Approval does not remove/reassign the absent worker in the planning. See P1-04. | Service tests cover create/duplicate/approve/reject and balance; API lifecycle test was skipped. |
| **FR-05 Compliance and rules engine** | Six preserved checks: PDE presence, weekly hours, absence coverage, leave balance, availability and a coverage threshold; score/report and replacement ranking. | `MAX_HEURES_JOUR` and `CONGES_MIN_ANNUELS` are declared but not evaluated. Inputs and some metrics are baseline/static; this is not independently validated legal compliance. See P1-01 and P1-02. | Parity/boundary tests pass; no legal review or production-data evaluation was performed. |
| **FR-06 AI assistant** | Hugging Face and OpenRouter adapters; configurable model; OpenRouter free-ID checks and provider fallback disabled; native tool schemas; bounded five-round/twenty-call loop; role checks at execution; safe generic client errors. | Writes are not server-confirmed; provider status means configuration is present, not that a live model is available. The only evaluation is a single synthetic live smoke test, not comparative regression evaluation. See P0-01 and P1-06. | Mocked agent/provider/error tests pass. No live provider request was made. |
| **FR-07 Notifications** | Employee can view personal and team notices and mark them read; workflows create notifications. | No manager-facing notification composer. `TOUS` messages share one `lu` flag across employees, so one employee's read action marks the shared record read for everyone. See P2-02. | Service tests cover filtering/read behavior; API integration was skipped. |
| **FR-08 Dashboard and analytics** | Dashboard, staffing charts, hour gauge, alerts, forecast display and action history render from API responses. | Coverage, hours, absences, alerts and forecast are prototype/reference data, not live analytics or predictive results. Dashboard labels some reference values as current-looking KPIs. See P1-02. | Component tests cover app navigation, not analytical correctness; PostgreSQL route tests were skipped. |

## Detailed findings and stabilization backlog

Priority meanings: **P0** blocks release for real HR data or decisions; **P1**
should be resolved before Baseline V1.0 is declared stable; **P2** can be
deferred if the single-pharmacy/prototype limits are accepted and documented.

### P0 — Release blockers

#### P0-01 — AI writes have no server-enforced confirmation

- **Affected component:** Agent orchestration, dispatcher, planning/leave mutations.
- **Evidence:** The loop forwards model tool calls to execution in
  [`agent.py`](../backend/app/agent/agent.py#L16) and the dispatcher invokes the
  service after role/schema checks in
  [`dispatch.py`](../backend/app/services/dispatch.py#L37). The documented
  limitation states that write intent is prompt policy and backend confirmation
  is absent in [`agent-architecture.md`](agent-architecture.md#L30).
- **Problem:** A model-produced write executes in the current request once its
  role and arguments pass validation. There is no server-side pending operation
  that binds a human confirmation to the exact action. This is a missing control,
  not evidence that a specific exploit was reproduced.
- **Correction:** Require a confirmation step for state-changing agent actions.
  Bind the pending operation to authenticated user/session and exact arguments;
  make it expiring and single-use; retain transaction-bound audit records. Do not
  add new HR/legal rules as part of this control.
- **Acceptance criteria:** Tests prove that untrusted user/tool text alone cannot
  commit a write; only an explicit confirmation for the displayed operation can
  commit it; changed arguments, another identity, expired confirmation and replay
  are rejected; successful and failed outcomes are audited without logging
  prompts or full tool output.

#### P0-02 — PostgreSQL/API release gate has no local pass evidence

- **Affected component:** Backend API, Alembic migrations, relational repository,
  integration and browser workflow.
- **Evidence:** [`test_integration.py`](../backend/tests/test_integration.py#L10)
  skips the entire PostgreSQL/API module if `TEST_DATABASE_URL` is unset. It
  creates a random schema and exercises auth, routes, lifecycle, reports,
  rollback and mocked provider behavior. The CI workflow configures
  `REQUIRE_TEST_DATABASE` and runs the database suite in
  [`ci.yml`](../.github/workflows/ci.yml#L24), but no CI execution was verified.
- **Problem:** Unit tests and frontend checks cannot establish migration,
  transaction, route authorization or real database behavior. The integration
  suite was the one skipped test module in this audit.
- **Correction:** Run the existing suite and E2E against a disposable dedicated
  PostgreSQL database; review the CI result before release. Never point the
  schema-creating fixture at user/development data.
- **Acceptance criteria:** CI passes with `REQUIRE_TEST_DATABASE=1`; the
  PostgreSQL/API tests execute rather than skip; migration, concurrent absence
  approval, reset/audit, commit rollback, PDF signatures and browser leave
  workflow pass against a disposable database; the run is recorded in current
  validation documentation.

### P1 — Before Baseline V1.0 stabilization

#### P1-01 — Compliance score is not a complete or legally validated check

- **Affected component:** Rules engine, compliance API/UI, PDFs, prompts and
  product wording.
- **Evidence:** The active rule functions are
  [`engine.py`](../backend/app/rules/engine.py#L42); `MAX_HEURES_JOUR` and
  `CONGES_MIN_ANNUELS` are constants without corresponding checks at
  [`engine.py`](../backend/app/rules/engine.py#L5). The score is a simple ratio
  of positive checks at [`engine.py`](../backend/app/rules/engine.py#L272).
  The UI labels reference data and disclaims independent legal validation in
  [`Compliance.tsx`](../frontend/src/features/compliance/Compliance.tsx#L17).
- **Problem:** A numerical score can be mistaken for a comprehensive legal
  conclusion even though only the preserved prototype checks run and some inputs
  are static. A disclaimer reduces, but does not eliminate, this decision risk.
- **Correction:** Obtain a verified rule inventory and owner sign-off before
  adding rules. Until then, scope the feature as a prototype/reference
  diagnostic, make baseline provenance visible everywhere the score appears,
  and avoid claiming legal compliance.
- **Acceptance criteria:** Each displayed check has an approved source, owner,
  effective date, implementation and boundary tests; the report clearly
  separates live from baseline inputs; product wording does not imply
  certification; edge cases and score behavior are approved by the business and
  legal stakeholders.

#### P1-02 — Dashboard and forecast values are seeded prototype data

- **Affected component:** Seed, repository, dashboard, alerts, team summaries,
  compliance reports and PDFs.
- **Evidence:** `dashboard()` reads metadata and the `"baseline"` plan in
  [`dashboard.py`](../backend/app/services/dashboard.py#L1); the seed creates
  fixed monthly forecast values in [`seed.py`](../backend/app/db/seed.py#L27).
  Defaults include 94% coverage, 187/210 hours, two monthly absences and three
  alerts in [`defaults.py`](../backend/app/db/defaults.py#L141). The dashboard
  presents them as RH indicators in [`App.tsx`](../frontend/src/app/App.tsx#L98).
- **Problem:** The seeded data is fictional and dates are from 2025. Several
  screens label reference data, but the main dashboard KPIs appear current.
  The forecast is a fixed list, not a predictive calculation. PDFs also combine
  baseline compliance with current absence data.
- **Correction:** Decide whether V1.0 is demo-only or operational. For demo-only,
  add a persistent, prominent demo/reference marker. For operational use,
  define metric provenance and calculate them from current records; keep any
  reference benchmark separate and visibly named.
- **Acceptance criteria:** Every KPI/forecast identifies its source, period and
  update time; tests demonstrate that representative current-state changes
  change the live metric while reference data remains unchanged; no 2025 sample
  data is presented as current production data.

#### P1-03 — Employee and contract maintenance is absent

- **Affected component:** Employee/contract management API, database and manager
  UI.
- **Evidence:** The manager API only exposes a read endpoint at
  [`management.py`](../backend/app/api/management.py#L16); the frontend renders
  the roster and reference balances without edit controls in
  [`Team.tsx`](../frontend/src/features/employees/Team.tsx#L15). Employee rows
  are created by initial seed at [`seed.py`](../backend/app/db/seed.py#L31).
  Architecture documentation explicitly says employee CRUD was not added in
  [`architecture.md`](architecture.md#L54).
- **Problem:** Names, role, qualification, availability, weekly hours and
  balances cannot be maintained through the product. A changed roster/contract
  requires out-of-band database/seed work; there is no contract history.
- **Correction:** Decide whether employee/contract CRUD is in Baseline V1.0. If
  yes, define fields, authorization, effective dates, validation and audit
  requirements before implementation. If no, explicitly defer it and document
  the supported external provisioning process.
- **Acceptance criteria:** Either an approved scope exclusion is visible in
  release documentation, or authorized manager workflows update validated
  records transactionally, expose current versus baseline state, and have
  integration tests for edits, invalid changes and audit history.

#### P1-04 — Approved leave does not reconcile the live planning

- **Affected component:** Leave service, planning repository, manager
  approval/rejection UI.
- **Evidence:** Approval sets the replacement on the absence and saves the
  absence record at [`leave.py`](../backend/app/services/leave.py#L87), but
  does not alter planning assignments. The planning page says modifications
  happen in the AI agent and only renders the table in
  [`Planning.tsx`](../frontend/src/features/planning/Planning.tsx#L21).
  The manager rejection button sends no reason at
  [`Leave.tsx`](../frontend/src/features/leave/Leave.tsx#L26).
- **Problem:** After approval, the absent employee can remain in the live plan
  while the replacement is only recorded on the absence. Staffing charts and
  planning can therefore disagree with the approval. Managers cannot supply a
  rejection reason through the UI.
- **Correction:** Agree the intended workflow first: whether approval should
  update planning and whether a replacement must be confirmed. Implement that
  transition atomically, or clearly label approval as absence-only and surface
  unresolved staffing. Add a reason input only if the business requires one.
- **Acceptance criteria:** One integration workflow proves the approved
  absence, planning assignments, replacement qualification/availability,
  notifications, balance and audit record remain consistent after commit and
  rollback; rejection reason behavior matches the approved business decision.

#### P1-05 — Durable audit events have no operator read path

- **Affected component:** Audit service/model, manager API and history UI.
- **Evidence:** `AuditEvent` is a separate table in
  [`entities.py`](../backend/app/models/entities.py#L79), populated by
  [`audit.py`](../backend/app/services/audit.py#L6), and deliberately survives
  application reset per [`agent-architecture.md`](agent-architecture.md#L17).
  The existing history endpoint reads resettable `Action` records in
  [`management.py`](../backend/app/api/management.py#L32); no audit-event query
  endpoint or UI is present.
- **Problem:** Durable events exist in the database but managers/operators
  cannot review them through the application. The history page is not the
  durable audit log.
- **Correction:** Decide who may review/export audit events, required filters,
  retention and privacy policy. Add a manager/operator-only read path with
  pagination and redaction if audit review is a Baseline requirement.
- **Acceptance criteria:** Tests show business events remain after reset,
  rolled-back business writes do not appear committed, unauthorized users
  cannot read the log, and responses contain no credentials, prompts or full
  model/tool outputs.

#### P1-06 — Model evaluation is only a single smoke test

- **Affected component:** Provider test/evaluation and chat status UI.
- **Evidence:** [`provider_test.py`](../backend/app/agent/provider_test.py#L99)
  runs one synthetic two-tool scenario and checks French output, IDs/results
  and multiple rounds. `/chat/status` reports whether configuration is present
  at [`chat.py`](../backend/app/api/chat.py#L24); the UI labels configured
  state “Agent actif” at [`App.tsx`](../frontend/src/app/App.tsx#L77).
- **Problem:** The smoke test is useful for connectivity and tool compatibility,
  but it does not compare models, test a stable task set, measure regressions,
  or demonstrate live availability from the status endpoint. A configured
  provider can still be unreachable or lack tool support.
- **Correction:** Keep the smoke test as a preflight. If model selection is a
  release criterion, define a small versioned synthetic evaluation set and
  score tool selection, argument correctness, French response, error handling,
  latency and tokens. Change UI wording to “configured” unless a live check is
  actually performed.
- **Acceptance criteria:** The evaluation is repeatable without production
  employee data, records model/version and measured calls, includes provider
  failure/rate-limit cases, and uses agreed thresholds; UI status semantics
  match what the endpoint actually verifies.

#### P1-07 — Validation documentation and CI evidence are stale/incomplete

- **Affected component:** README, validation record and CI quality gates.
- **Evidence:** README still says runtime validation is pending dependency
  installation at [`README.md`](../README.md#L5); `docs/validation.md` is dated
  2026-11-24 and records frontend tools as missing. Current audit runs completed
  frontend lint/tests/build and backend unit tests. CI runs `pytest -q` without
  coverage reporting at [`ci.yml`](../.github/workflows/ci.yml#L51).
- **Problem:** Readers cannot tell which claims are current. CI does not report
  coverage or enforce an agreed minimum; the local 55% overall figure is
  depressed by the skipped integration module and untested files.
- **Correction:** Refresh validation evidence after the disposable PostgreSQL
  CI run. Decide and document coverage scope/threshold from a verified baseline;
  add coverage reporting/gating only after that threshold is agreed.
- **Acceptance criteria:** Documentation has a dated command/result matrix;
  required CI checks fail if integration tests unexpectedly skip; coverage
  report scope and threshold are explicit and a known baseline passes.

### P2 — Deferrable improvements, subject to release scope

#### P2-01 — Authentication lifecycle and throttling are ops-dependent

- **Affected component:** Login, account provisioning and deployment edge.
- **Evidence:** User creation is CLI-only in
  [`create_user.py`](../backend/app/db/create_user.py#L11); Nginx limits login
  requests in [`nginx.conf`](../frontend/nginx.conf#L1), while the API itself
  has no login-attempt limiter. Deployment docs require the backend to remain
  private.
- **Problem:** Account disable/password reset and lockout/recovery are manual
  operational tasks. If a deployment exposes the backend around the Nginx
  limiter, the edge throttle is bypassed.
- **Correction:** Keep the backend private and document secure CLI provisioning
  for the intended single-site deployment, or define account lifecycle and
  application-level throttling requirements before wider deployment.
- **Acceptance criteria:** Deployment tests verify the backend is not
  externally reachable; login throttling is effective through the trusted
  ingress; account disable/revocation procedures are tested and documented.

#### P2-02 — Shared notification read state is global

- **Affected component:** Notification repository/service and employee portal.
- **Evidence:** Team notifications use destination `"TOUS"` and mark-read
  changes that record for all recipients in
  [`helpers.py`](../backend/app/repositories/helpers.py#L47). The migration
  audit identifies this as preserved prototype behavior.
- **Problem:** One employee marking a team notice read changes its state for
  every employee. This may be intentional legacy behavior but does not provide
  per-recipient acknowledgement.
- **Correction:** Confirm whether shared acknowledgement is intended. If not,
  persist per-user read state without changing the existing message semantics.
- **Acceptance criteria:** Two employees receive the same notice; reading it as
  one user changes only that user's state, with integration coverage.

#### P2-03 — Production font policy conflicts with the external font import

- **Affected component:** Frontend CSS and Nginx Content Security Policy.
- **Evidence:** [`styles.css`](../frontend/src/styles.css#L1) imports Google
  Fonts; [`nginx.conf`](../frontend/nginx.conf#L10) allows styles/fonts only
  from `'self'` (plus inline styles).
- **Problem:** Production CSP blocks that import and the font host. System
  fallbacks preserve rendering, but typography differs and the browser still
  attempts an external request.
- **Correction:** Prefer self-hosted fonts or remove the external import; only
  allowlist an external host if the privacy and CSP decision is explicit.
- **Acceptance criteria:** A production build served with the supplied CSP has
  no blocked font requests and the intended fallback/rendering is verified.

#### P2-04 — Large initial frontend bundle

- **Affected component:** Vite production build, especially charting/chat views.
- **Evidence:** The audited build emitted a 1,021.21 kB minified JS chunk and a
  Vite warning; `build` is configured in
  [`package.json`](../frontend/package.json#L8).
- **Problem:** Large initial download can delay first render on constrained
  connections. No user-visible break was observed in the build.
- **Correction:** Measure production load, then consider route-level splitting
  for low-frequency manager/report views and charting code.
- **Acceptance criteria:** Agree a transfer/initial-render budget and meet it
  in a production build without regressions in route loading.

#### P2-05 — Singleton lock and single-pharmacy assumptions limit throughput

- **Affected component:** Relational repository and request transaction scope.
- **Evidence:** Repository operations acquire a row lock in
  [`store.py`](../backend/app/repositories/store.py#L19). Architecture docs
  state the lock spans the agent provider request and does not support
  high-throughput/multi-tenant operation in
  [`architecture.md`](architecture.md#L38).
- **Problem:** A slow model call can hold the state lock and serialize unrelated
  requests. This is an accepted prototype trade-off, not a defect if the
  single-pharmacy, low-concurrency limit is intentional.
- **Correction:** Keep the documented limit for V1.0 or establish workload
  targets and measure contention before changing transaction boundaries.
- **Acceptance criteria:** Expected concurrent users and latency limits are
  recorded; load tests show the accepted envelope, or a separately approved
  design addresses measured contention.

## Architecture and operations review

- **Backend/API:** FastAPI routers are separated by auth, planning, absence,
  management, portal and chat. Pydantic request models reject extra fields;
  manager routers and the dispatcher enforce roles. The main middleware
  requires `X-PharmAssist` and checks browser `Origin` on unsafe methods.
  Endpoints use one transaction per request. API behavior is nevertheless
  unverified against PostgreSQL in this workstation.
- **Database:** SQLAlchemy models and two Alembic revisions provide relational
  employees, slots/assignments, absences, notifications, resettable legacy
  actions, users/sessions and separate audit events. The repository adapts a
  serialized, whole-store dictionary contract and locks one singleton state
  row. Seed/import is guarded by a PostgreSQL advisory lock and does not
  overwrite imported state. This is deliberately single-organization.
- **Frontend:** Strict TypeScript, React Query, role-routed manager/employee
  views, loading/error feedback, keyboard skip link, focus styles, responsive
  rules and reduced-motion handling are present. Four component test files
  cover basic navigation, planning rendering, leave behavior and chat Markdown.
  Tests mostly mock `fetch`; one Playwright workflow is configured for real
  leave approval but was not run.
- **AI/provider:** The official OpenAI SDK targets OpenRouter's compatible API;
  Hugging Face remains available. The free-model suffix is validated,
  provider fallback and SDK retries are disabled, and user-facing provider
  failures are sanitized. The configured status is not a connectivity probe.
  No live model call was made.
- **Evaluation:** `provider_test.py` is a synthetic live smoke test, not a
  benchmark/evaluation module. No model-quality history, repeatability report,
  automatic routing or external monitoring exists.
- **Docker:** Compose keeps PostgreSQL persistent, backend internal, frontend
  loopback-published and sequences migrations/seed after DB health. Backend
  runs as a non-root user and its Docker ignore excludes `.env` and tests.
  Production HTTPS, `COOKIE_SECURE=true`, secret management and keeping the
  backend private remain deployment responsibilities. Compose build/runtime
  was not tested.
- **CI:** A GitHub Actions workflow provisions PostgreSQL, requires the test
  DB, runs Ruff/Pytest, frontend lint/typecheck/tests/build and Playwright.
  It does not publish/deploy, report coverage, run dependency/security scans,
  or pin GitHub Actions to immutable commit SHAs. Workflow execution was not
  verified here.
- **Secrets:** `.env.example` contains placeholders and an empty LLM key;
  `.env` is ignored by the project ignore rules and excluded from backend
  Docker context. The actual `.env` contents were not read or reproduced.
- **Documentation:** Architecture and migration docs candidly document
  single-pharmacy behavior, prototype rules, static data, dates and missing
  capabilities. Current README/validation status has not been reconciled with
  the checks that now pass.

## Explicitly absent or future-scope decisions

The following are documented as not implemented or are absent from the audited
API/UI. Their inclusion in Baseline V1.0 must be decided, not assumed:

- Employee CRUD, contract editing/history, and in-app account provisioning,
  password recovery or role administration.
- Direct structured planning editor; current planning changes are through the
  agent tools.
- Multi-day leave, cancellation, and explicit absence-to-planning reconciliation.
- Complete independently verified legal rules, dynamic forecasting and
  multi-period operational analytics.
- Read UI/API for durable audit events; cross-request operation idempotency and
  a durable confirmed-operation workflow.
- Multi-tenant support, automatic deployment, and higher-throughput
  concurrency.
- Repeatable model comparison/evaluation beyond the synthetic provider smoke
  test.

**Shift exchanges and digital attendance** are not present in the baseline and
are explicitly outside this audit's implementation scope; keep them for the
Release 01 scope decision. No code change or Release 01 feature was started
during this audit.
