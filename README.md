# PharmAssist migration

React/TypeScript + FastAPI + PostgreSQL migration of `../Pharma_ai`. Source business rules, scheduling, twelve agent tools and PDF exports are preserved. Source directory is untouched. See [migration audit](docs/migration-audit.md) and [architecture](docs/architecture.md).

**Status:** application code and verification suites are present. Source parity and agent-loop tests pass. Full API/database/frontend runtime validation remains pending dependency installation; see [validation evidence](docs/validation.md). Project dependencies were not installed by the agent.

## Manual setup (PowerShell)

Requirements: Python 3.12+, Node 22+, PostgreSQL 17+ (or Docker Compose). Run from `Pharm_assit`.

1. Copy `.env.example` to `.env`. Set a fresh database password and matching `DATABASE_URL`. Never commit `.env`.
2. Create an empty PostgreSQL database and user, or start only the supplied database with `docker compose up -d db`. The sample local connection uses port **5433**, avoiding the usual existing PostgreSQL port.
3. Install dependencies yourself:

```powershell
python -m venv backend/.venv
backend/.venv/Scripts/python.exe -m pip install -e './backend[dev]'
Set-Location frontend
npm.cmd install
Set-Location ..
```

If your `python` points to Python 3.11, use your Python 3.12 executable for the venv command. An empty `backend/.venv` may already exist from initial setup. Keep the generated `frontend/package-lock.json` for repeatable installs; CI and Docker use `npm ci` when that file exists.

4. Migrate, import, and provision accounts:

```powershell
Set-Location backend
.venv/Scripts/alembic.exe upgrade head
.venv/Scripts/python.exe -m app.db.seed
.venv/Scripts/python.exe -m app.db.create_user manager --role manager
.venv/Scripts/python.exe -m app.db.create_user marie --role employee --employee-id 3
```

The account command prompts for a password of at least 12 characters. No default login is created. Employee IDs are the original IDs 1–6. Use `--json path/to/store.json` for another prototype store. Import is repeatable and does not overwrite existing data. An empty database can instead use `python -c "from app.db.seed import seed; from app.db.session import SessionLocal; s=SessionLocal(); seed(s); s.commit()"` to seed original defaults without the JSON snapshot.

5. Start the backend from `backend`:

```powershell
.venv/Scripts/python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

6. Start the frontend in a second terminal from the `Pharm_assit` project root:

```powershell
Set-Location frontend
npm.cmd run dev
```

Open **http://localhost:5173**. Vite proxies `/api` to port 8000. Keep `ALLOWED_ORIGIN=http://localhost:5173`; use that exact browser hostname. API documentation: **http://127.0.0.1:8000/docs**. Unsafe API requests require header `X-PharmAssist: 1` and an authenticated cookie. Login itself requires the header but not a cookie. Swagger's default requests do not automatically add this header.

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
docker compose exec backend python -m app.db.create_user marie --role employee --employee-id 3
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

Deployment configuration and outstanding verification: [deployment notes](docs/deployment.md), [validation evidence](docs/validation.md).
