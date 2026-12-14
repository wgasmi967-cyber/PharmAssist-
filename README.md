# PharmAssist

An AI-assisted workforce management application for a pharmacy. It combines a React/TypeScript interface, a FastAPI backend, PostgreSQL, a deterministic scheduling rules engine and a tool-using French-language assistant.

## What it does

- **Planning and compliance:** manage weekly shifts and absences, then inspect each business rule and its affected employees and shifts. Compliance is shown as rule results, not a single score.
- **Shift exchanges:** employees request reciprocal swaps; the colleague accepts or declines; a manager decides. The backend checks the proposed swap and rechecks it before an atomic schedule update. Requests have expiration, cancellation, history and conflict protection.
- **QR attendance:** managers display a rotating, short-lived QR challenge. Authenticated employees record arrival and departure; managers review discrepancies, correct records with a reason and validate them. Actual attendance stays separate from planned shifts and payroll.
- **Contextual assistant:** dashboard actions analyze planning, explain rule violations, find conflicts, suggest solutions and summarize absences. The assistant can consult authorized exchange and attendance data and create an explicitly requested exchange; clock-in and clock-out require the QR interface.
- **Documents RH (M02):** managers navigate virtual employee folders, upload and review files, request missing documents and track replacements. Employees see their authorized documents and submit responses. Files use a private Supabase Storage bucket; metadata uses the existing database.

## AI Agent  Workflow 

The assistant uses versioned French prompts and a bounded tool-calling loop with Hugging Face or OpenRouter. Tool arguments pass schema validation and backend role checks before reaching the same services used by the UI. The authenticated account determines employee identity; prompts and model output cannot grant access. Scheduling and compliance decisions come from deterministic rules, not model-generated assertions. Business writes and their audit records share a database transaction.

This is a single-pharmacy prototype. It does not certify legal compliance, provide autonomous approval of exchanges, or classify attendance discrepancies as payable overtime. See the [agent architecture and limits](docs/agent-architecture.md), [application architecture](docs/architecture.md), and [Release 01 behavior](docs/workforce-management.md). The [migration audit](docs/migration-audit.md) records what was retained from the earlier prototype.

Release 01 verification used disposable PostgreSQL: 54 backend tests, 16 frontend tests, type checking, linting, a production build and a Chrome workflow covering exchange approval and QR attendance. See the [validation record](docs/validation.md) and [test commands](#tests-and-checks).

## Manual setup (PowerShell)

Requirements: Python 3.12+, Node 22+, PostgreSQL 17+ (or Docker Compose). Run from the repository root. No AI API key is needed for the non-AI workflows.

1. Copy `.env.example` to `.env`. Set `DATABASE_URL` to your PostgreSQL database; for a new database, choose a fresh password. Never commit `.env`.
2. Use an existing PostgreSQL database, create an empty one, or start only the supplied database with `docker compose up -d db`. The sample local connection uses port **5433**, avoiding the usual existing PostgreSQL port.
3. Install dependencies:

```powershell
python -m venv backend/.venv
backend/.venv/Scripts/python.exe -m pip install -e './backend[dev]'
Set-Location frontend
npm.cmd ci
Set-Location ..
```

If `python` points to an older or unrelated installation, use your Python 3.12 executable for the venv command. The committed `frontend/package-lock.json` keeps frontend installs repeatable.

4. Migrate the configured database:

```powershell
Set-Location backend
.venv/Scripts/alembic.exe upgrade head
.venv/Scripts/alembic.exe current
```

Back up an existing database before migrating it. The revision should now be `0014 (head)`. Existing employee passwords remain valid. Unused invitation links and Google connections stop working. Accounts still waiting for activation need a manager password reset. For a **new, empty** database only, import the sample data and create the first manager:

```powershell
.venv/Scripts/python.exe -m app.db.seed
.venv/Scripts/python.exe -m app.db.create_user manager --role manager
```

The import command loads the included prototype snapshot once. Manager creation prompts for a password of at least 12 characters. Managers are created through the operator command, not the app. In **Comptes**, a manager creates an account for an existing employee with a username and email. The app emails a generated temporary password, valid for 24 hours; the employee must replace it on first login. Username or email works on the login screen. Managers can issue a new temporary password, update the delivery email, and disable or restore access. Password changes and resets revoke existing sessions.

5. Start the backend from `backend`:

```powershell
.venv/Scripts/python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

6. Start the frontend in a second terminal from the `Pharm_assit` project root:

```powershell
Set-Location frontend
npm.cmd run dev
```

Open **http://127.0.0.1:5173**. Vite proxies `/api` to port 8000. Set `ALLOWED_ORIGIN=http://127.0.0.1:5173` in `.env` to match that browser address. API documentation: **http://127.0.0.1:8000/docs**. Unsafe API requests require header `X-PharmAssist: 1` and an authenticated cookie. Login itself requires the header but not a cookie. Swagger's default requests do not automatically add this header.

## Workspace and photos

See [M02 document management](docs/document-management.md) for Storage setup, document permissions, API routes, and production limits. M02 needs `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` in backend environment and a private `hr-documents` bucket. Database connection alone cannot access Storage.

Open **Employés → Annuaire** and select a person to add, replace, or remove their portrait. The manager can upload a still JPEG, PNG, or WebP up to 5 MB and 16 megapixels. Portraits are stored privately in PostgreSQL.

To show real pharmacy photos, put `pharmacy-dashboard.jpg` (landscape) and `pharmacy-login.jpg` (portrait) in `frontend/assets/` before building the frontend. JPEG, PNG, and WebP extensions are accepted. Supply photos you have permission to publish because login artwork is publicly accessible.

## Employee account email

Set `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM`, and `SMTP_STARTTLS` in the backend environment before creating or resetting employee accounts. The default port is `587` with STARTTLS. Use a dedicated sending mailbox and a valid sender address. A failed email is shown in **Comptes**; the manager can retry, which generates a fresh temporary password. Passwords appear in the outgoing email but are never returned by the API or stored in plaintext. Production requires HTTPS and secure cookies.

## OpenRouter model experimentation

Create an API key in your [OpenRouter account](https://openrouter.ai/keys), then put it only in the ignored local `.env` file or a deployment secret store. To switch from the existing Hugging Face provider, set:

```dotenv
LLM_PROVIDER=openrouter
LLM_BASE_URL=https://openrouter.ai/api/v1
LLM_API_KEY=your-openrouter-api-key
LLM_MODEL=openrouter/free
```

`LLM_MODEL` is required. Use `openrouter/free` or an explicitly free model ID ending in `:free`; paid model IDs are rejected before a request is sent. To try another model, change only `LLM_MODEL` and restart the backend. `openrouter/free` lets OpenRouter choose among its currently available free models; use a specific `:free` ID when you want a fixed model. Provider fallback is disabled, and the application does not retry failed requests or switch to Hugging Face. Free models may still have rate limits or be unavailable.

OpenRouter requests use the official OpenAI Python SDK pointed at OpenRouter's compatible API. SDK retries are disabled. The legacy Hugging Face provider remains available by setting `LLM_PROVIDER=huggingface`.

From `Pharm_assit/backend`, run the live smoke test against the configured provider and model:

```powershell
.venv\Scripts\python.exe -m app.agent.provider_test
```

This sends synthetic data only. It checks connectivity, a French final response, native function calls, tool-call IDs/results, and a multi-round tool exchange. It reports the returned model, latency, API-call count and token usage when returned by the provider. A model without native tool-calling support will fail the corresponding checks. Rate-limit errors are reported without automatic retries. Provider error bodies and credentials are not exposed to the client or logs; backend logs include exception type, upstream status and stack frames.

## Docker Compose

Set `ALLOWED_ORIGIN=http://localhost:8080` in `.env`; `COOKIE_SECURE=false` is for local HTTP only. Docker builds install dependencies inside images when you run them.

```powershell
docker compose up --build -d
docker compose exec backend python -m app.db.create_user manager --role manager
```

Open **http://localhost:8080**. PostgreSQL uses a persistent volume. The backend starts only after DB health passes, applies Alembic migrations, and imports once. `docker compose down` keeps the database volume; avoid `down -v` unless you intend to delete its contents.

Docker Compose forwards `LLM_PROVIDER`, `LLM_BASE_URL`, `LLM_API_KEY`, and `LLM_MODEL` from `.env` to the backend. The local `.env` example keeps the existing Hugging Face provider selected unless you explicitly switch it.

## Tests and checks

Without third-party packages, from `backend`:

```powershell
python -B -m unittest discover -s tests -p test_parity.py
python -B -m unittest discover -s tests -p test_agent_loop.py
python -B -m unittest discover -s tests -p test_services_tools.py
```

For the API integration tests and an application coverage percentage, install the `dev` optional dependencies and set `TEST_DATABASE_URL` to a dedicated PostgreSQL database where the test user may create schemas. Tests create and remove only randomly named `pharmassist_test_*` schemas.

```powershell
python -m pip install -e ".[dev]"
$env:TEST_DATABASE_URL = 'postgresql+psycopg://USER:PASSWORD@localhost:5433/TEST_DATABASE'
.venv\Scripts\python.exe -m pytest -q --cov=app --cov-report=term-missing
.venv\Scripts\python.exe -m ruff check app tests
```

The coverage report prints the line-coverage percentage and uncovered application lines. It includes the PostgreSQL/API tests only when `TEST_DATABASE_URL` is configured; otherwise those integration tests are explicitly skipped. Never point `TEST_DATABASE_URL` at user or development data. CI requires the test database. Source-comparison tests are skipped when the original sibling folder is absent; standalone rule-boundary, agent, service, and tool tests still run.

From `frontend`:

```powershell
npm.cmd run lint
npm.cmd run typecheck
npm.cmd test
npm.cmd run build
```

For browser workflow tests, use a **disposable** database: the test calls the existing reset operation. Provision `e2e-manager` (manager) and `e2e-marie` (employee ID 3) with the same test password. Start the backend against that database and set `E2E_PASSWORD` in the frontend terminal. Install Playwright's Chromium yourself (`npx playwright install chromium`), then run `npm.cmd run test:e2e`. Playwright starts Vite and tests against the real API, without business-data mocks.

`python -B scripts/verify_source.py` checks source hashes and Python/JSON syntax from the project root.

## Delivery

CI configuration lives in `.github/workflows/ci.yml`. GitHub discovers it when `Pharm_assit` is the repository root. If the parent workspace is the Git repository, place that workflow in its root `.github/workflows`; no files were created there because the migration scope forbids it. Workflow supports either checkout layout. It tests PostgreSQL/API, frontend lint/types/components/build, and the real browser leave workflow; it does not deploy.

Deployment configuration and limits: [deployment notes](docs/deployment.md).

## Request performance

See [performance changes and validation](docs/request-performance.md) for query budgets, write locking, request timing logs, and measured Supabase results.
