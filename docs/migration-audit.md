# Migration audit

Source: `../Pharma_ai` (read only). Target: this directory, initially empty.
All ten top-level source files were inspected, including the empty requirements file and gitignore. Git internals are not application inputs.

## Mapping

| Source | Target | Behavior |
|---|---|---|
| app.py | frontend/src/features | Dashboard and eight tabs: agent, planning, team, alerts, compliance, history/PDF, employees/leave, employee portal; light/dark mode |
| Rulesengine.py | backend/app/rules/engine.py | Six checks, report scoring and replacement ranking; injected inputs, original function bodies |
| tools.py | backend/app/services/{planning,leave,employees,compliance}.py and backend/app/agent/tool_schemas.py | All twelve handlers and their JSON tool schemas; original algorithms |
| store.py | backend/app/repositories/store.py | Original balance, notification and log helpers; relational persistence replaces JSON file I/O |
| data.py | backend/app/db/defaults.py | Original fictional fixtures used only for import/reset, pharmacy metadata and baseline reports |
| pharmassist_store.json | backend/seed/prototype.json | Current planning, four absences, six balances, two notifications and thirteen historical actions |
| agent.py | backend/app/agent/{agent,prompts,provider,context}.py | French manager/employee prompts, five-round tool loop and final summary |
| pdf_export.py | backend/app/reports/pdf.py | Both ReportLab exports, same content and layout |
| requirements.txt | backend/pyproject.toml | Source file is empty; dependencies derived from imports. Streamlit, pandas and Plotly removed |

## Rules and preserved limitations

- Four-hour shifts; 35-hour weekly ceiling; under-planning below 80% of contract. Daily 10-hour/rest/25-day constants are declared but have no implemented check. No new checks are invented.
- PDE required per existing slot; absent replacement must be qualified when the absent employee is PDE. Availability violations are orange. Coverage thresholds are **85 and 95**, despite the source docstring saying 90.
- Leave balance zero is red, 1–3 orange. Score is rounded successful checks / total checks × 100.
- Replacement excludes employees already scheduled anywhere that day, ignores the shift argument, ranks PDE +10, balance >5 +5, availability >=5 days +3.
- Generator balances shift counts within `contract // 4`, one preparer on Wednesday and two otherwise. It may produce `⚠️ AUCUN PDE DISPONIBLE`; that marker must survive persistence. Manual additions check availability but do not enforce weekly hours.
- Absence approval deducts one paid day, selects a replacement and notifies; it does not alter the planning and can succeed without a replacement. Rejection refuses already approved absences (despite its misleading restitution docstring). No multi-day leave or employee CRUD exists.
- Source compliance, replacement ranking, manager prompt, team balances/recent absences, staffing charts and headline metrics use static `data.py` inputs. Current planning, leave actions, employee balance/portal, notifications/history and PDF absence appendix use the JSON store. Preserve this split as database-backed **baseline** versus **current** records; label baseline displays. Do not silently recompute 94% coverage, 187/210 hours, 2 monthly absences or 3 alerts. Forecast values are the twelve literal source values, not predictive analytics.
- Notification `TOUS` read status is shared in the prototype; retained. Schedule `total_shifts` counts working days, not individual half-days. Sample dates remain 2025, historical timestamps 2026; never shift them to today.
- PDF typography/layout remains the prototype's, including standard font limitations.

## Required technical changes

- Actual provider is **Groq**, not Hugging Face; `configurer_gemini` is misleadingly named. Adapt to Hugging Face `InferenceClient` and configurable `HF_MODEL`, preserving prompt/tool mechanics. No live provider claim without credentials.
- Source identity is a dropdown, and all tools are exposed to employees with only prompt restrictions. Replace with password hashing and expiring server-side sessions; authorize REST and tools independently. Employees can access only their own schedule, absences, notifications and chat. Manager-only team data, reports, mutations and reset. No additional role.
- Validate tool schemas before dispatch. Invalid inputs return errors; unknown fields and cross-employee requests are denied. This is boundary/security validation, not new HR policy.
- Sessions and conversation transcripts are stored server side. SQL transaction and a locked singleton state row serialize mutations to preserve the prototype's whole-store semantics without lost updates. Snapshot records are decomposed into employees, slots/assignments, absences, notifications and action records.
- Repeatable import uses a recorded import marker and preserves existing employee/notification IDs and list order. Re-running import does not overwrite live changes. Reset restores `data.py` defaults through the original operation, not the imported JSON.

## Verification plan

Compare migrated rule outputs and tool results against source functions on matching fixtures (ignore timestamps only); test actual PostgreSQL import, transactions, API identity boundaries, leave lifecycle, planning guard, PDF signatures, mocked AI execution; frontend type/lint/build/component and real-API workflow checks. Report environment/provider/browser limits explicitly.

## Implementation decisions

- The user requested a dedicated `backend/app/agent/` directory and modular domain services/routers. No `ai/` or monolithic tool handler module remains.
- User explicitly reserved dependency installation for themselves. No further project package installs are authorized; validation that requires missing packages is reported as pending, not passing.
- Prompt migration preserves source string literals and context formatting, including the original declared rules. Security restrictions are enforced separately in the dispatcher.
- Mutable store reads return detached serialization snapshots, matching the old JSON read boundary. This prevents subsequent absence approval from rewriting an earlier action's pending-state details.
- The original employee dropdown exposed manager tabs to everyone. Authenticated employees now see only their portal and chat; there is no manager impersonation dropdown.
- Leave forms call the same migrated handlers directly instead of asking the model to reinterpret form fields. Model-independent forms remain usable without `HF_TOKEN`.
- Runtime providers, Docker images, and dependencies have not been installed or exercised in this environment. See `validation.md` for exact evidence.
