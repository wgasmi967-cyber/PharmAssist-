# Architecture

The target is a modular monolith. No production import reaches into `Pharma_ai`; it is only a read-only comparison input for migration tests.

```text
frontend/src/
  app/                 session-aware layout and role-specific routes
  components/          shared cards, metrics, loading/error feedback
  features/            auth, dashboard, planning, employees, leave,
                       alerts, compliance, history, portal, chat, documents
  hooks/               mutation handling and cache invalidation
  services/            typed fetch client, cookies and CSRF header
  types/               API data contracts

backend/app/
  main.py              application assembly and browser request protection
  api/                 auth, planning, leave, management, portal, chat, documents routers
  schemas/             validated request and response contracts
  services/            migrated planning, leave, employee, compliance handlers
  agent/               original prompts, context, tool schemas, five-turn loop,
                       Hugging Face provider adapter
  rules/               original deterministic calculations with injected inputs
  repositories/        SQL-backed store adapter and original state helpers
  models/              SQLAlchemy relational schema
  db/                  sessions, seed/import, explicit user provisioning
  reports/             migrated ReportLab PDF generation
  core/                environment settings and session authentication
```

## Request path

React → same-origin `/api` proxy → authenticated router → authorized dispatcher → domain service → repository transaction. Agent calls use that same dispatcher. Rules never depend on an LLM response. No client-provided role or identity is trusted for authorization.

Passwords use Argon2 through pwdlib. Random session tokens are sent only in HttpOnly, SameSite=Strict cookies; the database stores their SHA-256 digest, expiry and conversation. Set Secure cookies behind HTTPS. Employee identity is resolved through the authenticated user's employee foreign key. Unsafe requests require `X-PharmAssist: 1`; browser Origin must match configuration. Nginx throttles login requests. The backend is not publicly exposed in Compose.

Every request owns one SQL transaction. FastAPI's function-scoped dependency exits before sending success, so a commit failure cannot follow a successful response ([FastAPI dependency scope](https://fastapi.tiangolo.com/advanced/advanced-dependencies/)). A failed model request rolls back its tool writes and conversation together.

The singleton `application_state` row locks store operations until commit. This intentionally serializes this small single-pharmacy dataset, including while an agent request awaits its provider. It preserves the source's whole-store behavior; it is not a high-throughput or multi-tenant design. No automatic scheduling or background planning was invented.

## Persistence

Release 01 reuses the shared application-state lock for exchanges and attendance.
Exchanges reference dated occurrences of the published weekly slots and preserve
the affected rosters and times as snapshots. Attendance records preserve planned
times separately from actual timestamps. See [workforce management](workforce-management.md).

M02 stores document metadata and requests in separate relational tables. Binary files live in a private Supabase Storage bucket. Document review never changes attendance, leave, or structured employee information. See [document management](document-management.md).

Employee IDs and notification IDs remain unchanged. Absence identity is `(scope, employee_id, date)` with stable database IDs; source ordering is stored separately. Slots are keyed by scope/day/shift; assignments keep ordered labels and nullable employee IDs so the source's no-PDE marker survives. History IDs derive from source list positions. Multi-record leave, planning, notifications and history writes commit atomically.

`baseline` slots/absences and employee baseline balances preserve the original static reports. `current` records hold imported JSON state; `reference` slots hold the recurring schedule. Static pharmacy metadata, metrics, alerts, availability arrays and action details retain their natural JSON shapes inside relational records. This is not a single JSON document database.

Seed runs under a PostgreSQL advisory lock and imports only once. Subsequent runs leave live changes intact. The explicit reset action restores `data.py` defaults, as in the prototype. It does not remove users or sessions.

## Provider

The source actually used Groq. The requested Hugging Face adapter uses the compatible chat-completion/tool interface ([Hugging Face inference client](https://huggingface.co/docs/huggingface_hub/en/package_reference/inference_client)). `HF_TOKEN` and `HF_MODEL` stay server-side. No orchestration frameworks were added. Live inference requires a token and an available model/provider that supports tool calling.

## Preserved limits

See `migration-audit.md` for the source's static metrics, incomplete checks, leave/replacement behavior and dates. The UI labels baseline figures. No independent legal-compliance claim, forecasting engine, employee CRUD, multi-day leave, new role, or automatic deployment was added.
