# PharmAssist frontend integration guide

This guide is for frontend work on PharmAssist: improving layout, styling, accessibility, and performance while keeping the existing application behavior connected to its real API. Read it with the repository `README.md`, `docs/architecture.md`, `docs/workforce-management.md`, and `docs/m04-backend-implementation.md` before editing.

## Checkout and scope

At the time this guide was written, the checked-out integration branch is `master` and the worktree is clean. Confirm the repository's current default branch and `git status` before starting; create a separate frontend work branch from the up-to-date default branch as requested by the project owner. Keep existing local work intact.

The current checkout contains workforce management, attendance, and monthly attendance closing. It does **not** contain the M02 GED RH implementation or a document-management API. Do not design against guessed document endpoints, response fields, or backend behavior. If document management is included in the target branch, first inspect its actual API routes and schemas and update this guide from that implementation.

The task is frontend presentation and maintainability: improve styling, layout, responsive behavior, accessibility, and frontend performance. Preserve French UI copy, pharmacy identity, role boundaries, established workflows, and backend business rules. Avoid unrelated feature scope and avoid replacing real API data with static/demo data.

## Application map

The frontend is React + TypeScript + Vite, with React Router, TanStack Query, and Vitest. Main source areas:

| Path | Responsibility |
| --- | --- |
| `frontend/src/app/App.tsx` | Session bootstrap, role-specific routes, shell, theme, sidebar and account menu |
| `frontend/src/app/Navigation.tsx` | Pharmacy logo, role navigation and icons |
| `frontend/src/components/ui.tsx` | Shared cards, loading/error feedback, metrics and common UI primitives |
| `frontend/src/features/` | Page-level features: dashboard, planning, employees/accounts, leave, compliance/alerts, attendance/timesheets/closing, portal, exchanges, chat and history |
| `frontend/src/services/api.ts` | Same-origin API wrapper, cookie credentials, CSRF header, error handling |
| `frontend/src/hooks/useAction.ts` | Mutation helper and query-cache invalidation |
| `frontend/src/types/domain.ts` | Shared frontend contracts |
| `frontend/src/features/attendance/types.ts` | Attendance/timesheet/month-close contracts and formatting helpers |
| `frontend/src/styles.css`, `frontend/src/workspace.css` | Global theme, base styles and current workspace shell styles |
| `frontend/src/app/pharmacyPhotos.ts`, `frontend/assets/` | Optional real pharmacy photography and logo asset |

Prefer feature-local components/styles when a change belongs to one feature. Reuse shared UI components and design tokens when that helps consistency; avoid expanding the already-large global stylesheets with feature-specific rules. Preserve existing route structure unless an approved design requires a route change.

## Local API connection and request conventions

The browser calls same-origin `/api/...`. Vite proxies `/api` to `http://127.0.0.1:8000` in development; production Nginx routes `/api` to FastAPI. API paths passed to `api()` omit the `/api` prefix, for example `api('/employees')`.

Use `frontend/src/services/api.ts` for API calls. It:

- Sends the HttpOnly session cookie with `credentials: 'same-origin'`.
- Adds the required `X-PharmAssist: 1` header, including on writes.
- JSON-encodes ordinary request bodies and supports `Blob` uploads.
- Throws `ApiError(status, message)` on non-2xx responses. The backend commonly returns `{ "detail": "..." }`; do not silently treat HTTP errors as successful empty data.
- Dispatches `pharmassist-session-expired` for most 401 responses. `App.tsx` clears user-scoped cached data and ends the frontend session.

Do not store session tokens in JavaScript/localStorage, attach a client-supplied employee identity or role for authorization, or bypass the API wrapper with direct `fetch`. The backend is authoritative for authentication and permissions. Reads are not guaranteed to have a uniform JSON shape, so preserve the endpoint-specific response contracts below and inspect schemas/services before adding fields.

Unsafe requests require the CSRF header and an allowed browser origin. Keep normal GETs as reads; perform writes with the existing API wrapper and mutation flow. `useAction()` detects domain responses with `succes: false` or `erreur`, shows mutation errors in the UI, and invalidates related TanStack Query caches. Extend `invalidateActionQueries()` when adding a mutation that changes data represented by other cached screens.

## API contract used by the current frontend

All paths below are prefixed by `/api` in the browser. “Manager” means the backend enforces manager authorization; hiding a control in React is not security. Employee-scoped routes derive the employee from the authenticated session unless their documented query parameter is specifically manager-only.

| Area | Method and path | Access / purpose |
| --- | --- | --- |
| Session | `GET /auth/me` | Authenticated identity: `username`, `role` (`manager` or `employee`), `employee`, `must_change_password` |
| Session | `POST /auth/login` | Sign-in body `{ username, password }`; server sets session cookie |
| Session | `POST /auth/logout` | End current session |
| Session | `POST /auth/password` | Change password body `{ current_password, password }`; password must be at least 12 characters |
| Employee accounts | `GET /auth/accounts` | Manager: list managed accounts |
| Employee accounts | `POST /auth/accounts/{employee_id}` | Manager: create access for an existing employee; body `{ username, email }` |
| Employee accounts | `POST /auth/accounts/{employee_id}/reset` | Manager: reset credentials; body `{ email: string \| null }` |
| Employee accounts | `PATCH /auth/accounts/{employee_id}` | Manager: enable/disable; body `{ enabled: boolean }` |
| Dashboard | `GET /dashboard` | Manager: dashboard data (`pharmacy`, `metrics`, `employees`, `pde`, `compliance_score`, `staffing`, `baseline`) |
| Employees | `GET /employees` | Manager: array of employee records, including `has_photo` |
| Employee photos | `GET /employees/{employee_id}/photo` | Manager: private image bytes; 404 if no photo |
| Employee photos | `PUT /employees/{employee_id}/photo` | Manager: upload supported image as a Blob |
| Employee photos | `DELETE /employees/{employee_id}/photo` | Manager: remove photo |
| Absences | `GET /absences` | Manager gets absence data; employee gets own absence list |
| Absences | `POST /absences` | Create absence request body `{ employe, date, type_absence }`; employee identity/scope is checked server-side |
| Absences | `POST /absences/approve` | Manager: body `{ employe, date }` |
| Absences | `POST /absences/reject` | Manager: body `{ employe, date, motif }` |
| Planning | `GET /planning` | Manager: current planning |
| Planning | `POST /planning/modify` | Manager: `{ employe, jour, shift, action }` |
| Planning | `POST /planning/generate` | Manager: `{ remplacer_existant: boolean }` |
| Planning | `POST /planning/reference` | Manager: save current plan as reference |
| Planning | `POST /planning/reference/apply` | Manager: apply saved reference |
| Exchanges | `GET /exchanges` | Authenticated user's allowed exchange records; manager gets review scope, employee gets their scope |
| Exchanges | `GET /exchanges/options` | Employee: eligible exchange choices |
| Exchanges | `POST /exchanges` | Create exchange body `{ recipient_id, offered, requested, reason }`; dates use `YYYY-MM-DD/matin` or `YYYY-MM-DD/apres_midi` |
| Exchanges | `POST /exchanges/{exchange_id}/{action}` | Actions: `accept`, `decline`, `cancel`, `approve`, `reject`; server enforces who may act and revalidates the exchange |
| Portal | `GET /portal` | Employee's own schedule and portal data |
| Notifications | `GET /notifications` | Employee notifications and unread count |
| Notifications | `POST /notifications/read` | Mark current employee's notifications read |
| Compliance | `GET /compliance` | Manager: current rule-engine report |
| Alerts | `GET /alerts` | Manager: `{ alerts, forecast }` |
| History | `GET /history` | Manager: audit/action history array |
| Attendance | `GET /attendance` | Authenticated user's allowed attendance records |
| Attendance QR | `POST /attendance/challenge` | Manager: issue short-lived QR challenge; do not invent or retain QR tokens outside this flow |
| Attendance QR | `POST /attendance/events` | Employee: submit `{ token, event: START\|FINISH, record_id? }` from the QR flow |
| Attendance reports | `POST /attendance/reports` | Employee: report a discrepancy; body defined by `AttendanceReport` in `backend/app/schemas/requests.py` |
| Attendance corrections | `GET /attendance/correction-requests` | Employee sees own requests; manager may filter by `employee_id` |
| Attendance corrections | `POST /attendance/correction-proposals` | Employee: request correction using `AttendanceProposal` schema |
| Attendance corrections | `GET /attendance/correction-proposals` | Manager: pending correction proposals |
| Attendance corrections | `POST /attendance/correction-proposals/{proposal_id}/approve` or `/reject` | Manager: body `{ reason }` |
| Attendance review | `POST /attendance/manual`, `/attendance/corrections`, `/attendance/{record_id}/correct`, `/{record_id}/validate`, `/{record_id}/reopen` | Manager workflows; inspect schemas and service rules before changing forms or payloads |
| Timesheets | `GET /attendance/timesheets?period=day\|week\|month&date=YYYY-MM-DD&employee_id={id?}` | Manager projection; `date` anchors the period; employee filter is optional |
| Attendance exceptions | `GET /attendance/exceptions?period=day\|week\|month&date=YYYY-MM-DD&employee_id={id?}` | Manager projection of calculated exceptions |
| Additional-hours decisions | `GET /attendance/additional-hours?employee_id={id?}`, `POST /attendance/additional-hours` | Manager review. This does not classify payable overtime |
| Monthly close | `GET /attendance/months/{YYYY-MM-DD}` | Monthly status (date should identify the calendar month, conventionally day 1) |
| Monthly close | `POST /attendance/months/{month}/validate-normal`, `/validate`, `/close`, `/reopen` | Manager validation/close/reopen workflow; inspect the request schema, reopen requires `{ reason }` |
| Monthly close | `GET /attendance/months/{month}/finalized?version={n?}&employee_id={id?}` | Finalized historical snapshot; employee scope is backend-restricted |
| Assistant | `GET /chat/status`, `GET /chat/history` | Authenticated assistant provider status and conversation history |
| Assistant | `POST /chat` | Body `{ message }`; returns `{ response, actions }`. Model text is not proof an operation succeeded |
| Assistant | `DELETE /chat/history` | Clear the signed-in user's conversation |
| Assistant actions | `GET /attendance/actions`, `POST /attendance/actions`, `POST /attendance/actions/{action_id}/confirm` | Prepared attendance actions are reviewed and explicitly confirmed. Preserve the distinct confirmation step and display the actual backend result |
| PDF reports | `GET /reports/planning.pdf`, `GET /reports/conformite.pdf` | Manager downloads; use same-origin links so the browser sends the session cookie |

The authoritative route declarations are in `backend/app/api/`; request schemas are in `backend/app/schemas/requests.py` and `backend/app/schemas/attendance.py`; response assembly and permissions live in `backend/app/services/`, `backend/app/services/attendance_management.py`, `backend/app/services/attendance_projection.py`, and `backend/app/services/exchange.py`. Read those sources before relying on a row in this summary. The running API's `/docs` is useful for checking OpenAPI, but does not replace the service authorization rules.

## Important behavior the frontend must preserve

- `GET /auth/me` determines role and employee linkage. `App.tsx` renders distinct manager and employee route trees. A route guard or hidden button is only presentation; keep backend authorization intact.
- Employee accounts are access credentials for existing employee records. There is no public sign-up or employee CRUD API in this checkout.
- Attendance is actual-time evidence, separate from planned shifts. Arrival/departure use the rotating QR flow; do not add break tracking or treat discrepancy duration as payable overtime.
- Attendance timezone, historical availability, validation and month-closing rules are backend-derived. Display `planned_reference`, missing/unavailable values, and issue states honestly rather than inferring totals in the browser.
- An attendance month may be locked after closing. Surface backend conflict/error feedback; do not optimistically present a rejected write as saved.
- Exchange decisions and planning writes are revalidated by backend business rules. Keep pending/terminal statuses and decision history visible; do not reproduce eligibility rules only in React.
- Assistant output is untrusted text. Prepared action details come from the API and need an explicit confirmation action. Do not let chat bypass the attendance QR interface for clock events.
- Keep all visible copy in French. Keep dates and numbers localized for French while sending ISO dates/timestamps expected by the API.

## Design and code quality expectations

- Keep the existing pharmacy identity: logo/photo assets, green palette, light/dark themes, RH sidebar, and French product vocabulary. Reuse CSS custom properties (`--bg`, `--surface`, `--text`, `--muted`, `--border`, `--accent`, `--danger`, `--warning`) rather than introducing a competing palette.
- Keep the dashboard banner and its current content hierarchy. Do not reintroduce removed dashboard charts, duplicate compliance counters, compliance percentage UI, or the old Assistant RH reference-hours gauge without product approval.
- Maintain the sidebar's full-label and collapsed modes, remembered preference, smaller-screen drawer, and role-specific navigation. Do not add a duplicate “Équipe” section.
- Preserve responsive behavior, keyboard access, visible focus, semantic headings/labels, accessible control names, reduced-motion support, and adequate contrast in both themes.
- Keep loading, empty, error, success, disabled, and pending states legible. Do not use fake KPI values, static fixtures, or silent fallback content as if it came from the backend.
- Optimize measured bottlenecks: avoid duplicate queries, excessive rerenders, unbounded polling, oversized assets, and unnecessary dependencies. Keep cache keys and invalidation consistent with existing TanStack Query usage.
- Avoid broad component rewrites solely for visual polish. Split components when there is a clear responsibility boundary and the split improves reuse or comprehension.

## Before and after frontend work

1. Inspect branch/status and read the repository guidance/docs and relevant feature/API code. Report the scope and any product/design choice that needs the owner's decision before implementing it.
2. Make focused edits. Preserve unrelated changes and do not commit unless asked.
3. The owner requests relevant checks after implementation. The available checks are in `README.md` (`npm.cmd run lint`, `npm.cmd run typecheck`, `npm.cmd test`, `npm.cmd run build`; browser workflows use the documented disposable database setup). Do not run tests or checks unless the owner asks.
4. In the handoff, name changed files, summarize visual/behavior changes, state the checks actually run (or that none were run), and list remaining decisions or limitations.

## Primary source files

- Frontend route shell and role gates: `frontend/src/app/App.tsx`
- Shared navigation and brand: `frontend/src/app/Navigation.tsx`
- API wrapper and mutation/cache behavior: `frontend/src/services/api.ts`, `frontend/src/hooks/useAction.ts`
- Feature-specific UI: `frontend/src/features/`
- Backend routes: `backend/app/api/`
- Authentication/role enforcement: `backend/app/core/auth.py`, `backend/app/api/dependencies.py`
- Request/response schemas: `backend/app/schemas/`
- Domain rules and service behavior: `backend/app/services/`, `backend/app/rules/engine.py`
- Architectural overview: `docs/architecture.md`
- Attendance, monthly closing and frontend/backend limitations: `docs/m04-backend-implementation.md`
- Workforce exchanges and QR attendance: `docs/workforce-management.md`
