# BFCL evaluation

Each invocation creates a unique timestamp/UUID directory beneath the output root.
It contains `manifest.json` (selected IDs, dataset file hashes, configuration,
application commit and dirty status), `requests.jsonl` (returned model identities,
latency, usage and structured errors), official BFCL artifacts, and JSON/CSV reports.
The Python API and CLI both default to this package's `reports/` directory.

`invalid_tool_call_rate` measures invalid JSON, non-object arguments, unknown
functions, or arguments failing the JSON schema actually sent to the provider,
divided by all observed native calls. It is null when no calls were observed or
schemas could not all be checked. It does not measure task correctness.

Accuracy values in the report use fractions from 0 to 1. `coverage` distinguishes
`sample_subset`, `selected_categories`, and `full_benchmark`. BFCL's own aggregate
is retained as `bfcl_aggregate_accuracy`; missing categories contribute zero.
`official_overall_accuracy` is populated only with full scoring-category coverage.
Use a fixed `:free` model for comparisons: `openrouter/free` can change models,
and returned model IDs are recorded without claiming immutable model versions.
Runs remain sequential CLI jobs because compatibility shims affect process globals.

PharmAssist uses the official `bfcl-eval==2025.12.17` package as an optional evaluation dependency. BFCL owns dataset loading, response generation format, category scoring, and official accuracy calculations. PharmAssist only supplies a temporary OpenRouter model registry entry and collects telemetry.

Install the optional dependency in the backend environment:

```powershell
pip install -e ".[evaluation]"
```

Configure `LLM_PROVIDER=openrouter`, `LLM_API_KEY`, `LLM_BASE_URL`, and a free `LLM_MODEL` (`openrouter/free` or an ID ending in `:free`). Run a one-sample smoke benchmark:

```powershell
python -m app.agent.evaluation.runner --model "$env:LLM_MODEL" --samples 1
```

Run full selected categories with `--samples 0`, or choose categories explicitly:

```powershell
python -m app.agent.evaluation.runner --model "$env:LLM_MODEL" --categories simple_python,multiple,parallel,parallel_multiple,irrelevance,multi_turn_base,multi_turn_miss_param --samples 0
```

Generated BFCL `result/` and `score/` artifacts plus `bfcl_report.json` and `bfcl_report.csv` are written under `evaluation/reports/` and ignored by Git. Reports record BFCL version, exact model ID, categories, subset size, official category accuracy, official overall accuracy, invalid-call rate, latency, tokens, provider errors, and rate-limit failures. A run with `--samples > 0` is a limited subset and must not be compared as a full leaderboard score.

The official BFCL CLI only accepts model IDs registered by BFCL. The adapter therefore registers a temporary alias and uses BFCL's own OpenAI-completions handler and evaluators against OpenRouter's compatible endpoint. No PharmAssist tools, database, employee records, prompts, or production agent loop are loaded.

BFCL 2025.12.17 eagerly imports its unrelated Qwen provider; that provider imports optional `soundfile`, which may be absent even when `pip check` is clean. The adapter isolates that provider-only registry import and preserves the official OpenAI handler, dataset, generation, and scoring paths. Other missing dependencies, BFCL API mismatches, and platform loader errors are reported with their original exception and traceback.
