# Validation evidence

## Release 01 — 2026-11-28

Verification used a disposable PostgreSQL database, not the development database.

| Check | Result |
|---|---|
| Backend `pytest -q` with `TEST_DATABASE_URL` | 54 passed, including 31 subtests |
| Frontend Vitest | 16 passed |
| Frontend TypeScript, ESLint and production build | Passed |
| Backend Ruff | Passed |
| Alembic upgrade from `0002` to `0004`, downgrade, then re-upgrade | Passed; seeded planning survived |
| Chrome workflow with FastAPI and PostgreSQL | Exchange request, acceptance and approval; QR URL, arrival, departure, validation and reopening passed |

Backend tests cover exchange authorization, competing requests, revalidation and rollback, QR expiry and replay, employee isolation, correction history and daylight-saving elapsed time. The browser check opened the QR URL directly. A physical phone-camera scan, Docker startup and live provider calls for new assistant tools were not tested on this workstation. See [README test commands](../README.md#tests-and-checks) to repeat verification using a dedicated test database.

## Initial migration record — 2026-11-24 (historical)

The results below describe an earlier environment before dependencies were available. They are preserved as the migration handoff record; the Release 01 results above are current.

| Check | Result |
|---|---|
| Python 3.12 `unittest discover -s tests -p test_parity.py` | **13 passed** |
| Python 3.12 `unittest discover -s tests -p test_agent_loop.py` | **3 passed** |
| Existing Ruff `check app tests alembic` | **Passed** with configured error checks |
| `scripts/verify_source.py` | **10 source file hashes unchanged; 49 Python files parse; JSON manifests/seed parse** |
| Independent application code review | No concrete critical/important defect identified; runtime verification explicitly outstanding |
| Full `pytest -q -p no:cacheprovider` | **Blocked**: default Python points to an unrelated OneDrive virtual environment; importing pytest fails with `OSError: [Errno 22] Invalid argument` |
| `npm test -- --reporter=dot` | **Blocked**: `vitest` not installed |
| `npm run typecheck` | **Blocked**: `tsc` not installed |
| `npm run lint` | **Blocked**: `eslint` not installed |
| `npm run build` | **Blocked** at `tsc`; no production build produced |
| PostgreSQL migration/API/integration/PDF runtime tests | **Not run**: required project Python dependencies are absent; PostgreSQL executable availability alone is insufficient |
| Browser workflow | **Not run**: frontend/Playwright dependencies absent |
| Docker Compose build/health | **Not run**: Docker command unavailable |
| Live Hugging Face | **Not run**: no token supplied; provider mocked in agent tests |

The initial package-install attempt on 2026-11-21 failed while retrieving build dependencies, before application packages installed. It has ended. No installation was retried after the user's instruction. The separate user-requested Codex skill installations are not project dependencies.

## Verified behavior

Tests compare all six rule outputs and aggregate report against the original Python functions; coverage, leave and weekly-hour thresholds; replacement ranking for six employees across seven days and both shifts; planning preview/generation/reference; manual PDE/availability safeguards; leave approval, duplicate/rejection paths and balance; employee schedule/notification view; original prompt/context strings; imported JSON state behavior. Timestamps alone are omitted from structural report comparisons.

The agent-loop suite executes migrated employee logic through a test dispatcher, with mocked external model responses. It covers tool result forwarding, final history, malformed JSON and five-round summary cutoff. Authorization itself is covered in the prepared integration suite, **not claimed runtime-verified here**.

## Prepared checks requiring installation

`tests/test_integration.py` uses actual PostgreSQL and FastAPI, creating a disposable schema per test. It exercises Alembic, idempotent import, exact state roundtrip, authenticated reads, role/ownership checks, concurrent approval, history snapshots, preview/reference/reset operations, CSRF, tool validation, PDFs, provider failure rollback and transaction errors.

Frontend tests cover schedule rendering, leave request payload/result, rejected actions and employee route isolation. Playwright covers a real employee request, manager approval, updated balance, forbidden team access and mobile width. These tests and CI have **not yet passed** in this environment.

Run the commands in README after manual dependency installation. Do not treat this handoff as a verified deployment or independently certified legal-compliance system.
