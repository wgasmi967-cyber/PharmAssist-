"""Aggregate official BFCL scores and inference telemetry."""

import csv
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from .schemas import BFCLConfig, BFCLReport


def _read_json_lines(path: Path) -> list[dict]:
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def _numbers(value):
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return [float(value)]
    if isinstance(value, list):
        result = []
        for item in value:
            result.extend(_numbers(item))
        return result
    return []


def percentile(values: list[float], fraction: float) -> float | None:
    """Return an interpolated percentile without adding a numeric dependency."""
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return round(ordered[0], 6)
    position = (len(ordered) - 1) * fraction
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    return round(ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower), 6)


def _category_scores(score_dir: Path, alias: str) -> dict[str, dict]:
    scores = {}
    for path in score_dir.joinpath(alias).rglob("*_score.json"):
        rows = _read_json_lines(path)
        if not rows or "accuracy" not in rows[0]:
            continue
        category = re.sub(r"^BFCL_v\d+_", "", path.stem).removesuffix("_score")
        scores[category] = {
            "accuracy": rows[0]["accuracy"],
            "correct_count": rows[0].get("correct_count"),
            "total_count": rows[0].get("total_count"),
        }
    return scores


def _official_overall(score_dir: Path, alias: str, model: str) -> float | None:
    path = score_dir / "data_overall.csv"
    if not path.exists():
        return None
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if row.get("Model") in {alias, alias.replace("_", "/"), f"PharmAssist OpenRouter ({model})"}:
                value = row.get("Overall Acc")
                try:
                    return float(value.strip().removesuffix("%")) / (100 if value.endswith("%") else 1)
                except (TypeError, ValueError):
                    return None
    return None


def build_report(config: BFCLConfig, bfcl_version: str, alias: str) -> BFCLReport:
    """Read BFCL-generated artifacts and write PharmAssist metadata reports."""
    config = config.validate()
    root = config.output_dir
    result_dir = root / "result" / alias
    score_dir = root / "score"
    manifest_path = root / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
    requests = _read_json_lines(root / "requests.jsonl")
    scores = _category_scores(score_dir, alias)
    result_rows = []
    for path in result_dir.rglob("*_result.json"):
        result_rows.extend(_read_json_lines(path))

    latencies = []
    input_tokens = []
    output_tokens = []
    provider_errors = 0
    rate_limit_failures = 0
    for row in result_rows:
        latencies.extend(_numbers(row.get("latency")))
        input_tokens.extend(_numbers(row.get("input_token_count")))
        output_tokens.extend(_numbers(row.get("output_token_count")))
        result = str(row.get("result", ""))
        if result.startswith("Error during inference:"):
            provider_errors += 1
            if "429" in result or "RateLimit" in result:
                rate_limit_failures += 1

    # Scorer detail rows are task failures, not malformed tool calls. Use only
    # native calls observed at the provider boundary for this separate metric.
    tool_count = sum(row.get("native_tool_calls", 0) for row in requests)
    invalid_count = sum(row.get("invalid_tool_calls", 0) for row in requests)
    unchecked_count = sum(row.get("schema_unchecked_calls", 0) for row in requests)
    if requests:
        latencies = [row["latency_seconds"] for row in requests if row.get("status") == "ok"]
        provider_errors = sum(row.get("status") == "error" for row in requests)
        rate_limit_failures = sum(row.get("http_status") == 429 for row in requests)
    selected_ids = manifest.get("selected_ids", {})
    totals = manifest.get("category_available_counts", {})
    partial_samples = any(len(ids) < totals.get(category, len(ids)) for category, ids in selected_ids.items())
    scoring_categories = set(manifest.get("all_scoring_categories", []))
    missing_categories = sorted(scoring_categories - set(config.categories))
    complete = bool(scoring_categories and selected_ids) and not missing_categories and not partial_samples
    complete = complete and all(scores.get(category, {}).get("total_count") == totals.get(category)
                                for category in scoring_categories)
    coverage = "full_benchmark" if complete else (
        "sample_subset" if partial_samples or (not selected_ids and config.samples_per_category > 0)
        else "selected_categories"
    )
    overall = _official_overall(score_dir, alias, config.model)

    metrics = {
        "benchmark": "BFCL",
        "benchmark_version": bfcl_version,
        "run_id": manifest.get("run_id"),
        "execution_date": datetime.now(timezone.utc).isoformat(),
        "model_id": config.model,
        "actual_model_ids": sorted({row["actual_model"] for row in requests if row.get("actual_model")}),
        "dynamic_model_routing": config.model == "openrouter/free",
        "model_identity_note": "Provider-returned identities are recorded, not immutable weight versions; dynamic routing is unsuitable for fixed-model comparisons.",
        "actual_model_unreported_requests": sum(row.get("status") == "ok" and not row.get("actual_model")
                                                for row in requests),
        "configuration": manifest,
        "provider": config.provider,
        "request_timeout_seconds": config.timeout_seconds,
        "categories": list(config.categories),
        "samples_per_category": config.samples_per_category,
        "limited_subset": not complete,
        "coverage": coverage,
        "missing_scoring_categories": missing_categories,
        "selected_ids": selected_ids,
        "official_accuracy_by_category": scores,
        "official_overall_accuracy": overall if complete else None,
        "bfcl_aggregate_accuracy": overall,
        "aggregate_note": "BFCL aggregate; missing categories contribute zero. Subsets are not leaderboard scores.",
        "accuracy_unit": "fraction_0_to_1",
        "invalid_tool_call_rate": (invalid_count / tool_count) if tool_count and not unchecked_count else None,
        "native_tool_calls": tool_count,
        "invalid_tool_calls": invalid_count,
        "schema_unchecked_calls": unchecked_count,
        "invalid_tool_call_definition": "Invalid JSON, non-object arguments, unknown function, or arguments failing the sent JSON schema; denominator: all observed native tool calls. Null if none or schema checks are incomplete.",
        "latency_p50_seconds": percentile(latencies, 0.50),
        "latency_p95_seconds": percentile(latencies, 0.95),
        "input_tokens": int(sum(input_tokens)) if input_tokens else None,
        "output_tokens": int(sum(output_tokens)) if output_tokens else None,
        "provider_errors": provider_errors,
        "rate_limit_failures": rate_limit_failures,
        "evaluated_samples": len(result_rows),
    }
    report_base = root / "bfcl_report"
    json_path = report_base.with_suffix(".json")
    csv_path = report_base.with_suffix(".csv")
    json_path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["run_id", "requested_model", "actual_models", "coverage", "category", "accuracy", "correct_count", "total_count"])
        prefix = [metrics["run_id"], config.model, "|".join(metrics["actual_model_ids"]), coverage]
        for category, score in scores.items():
            writer.writerow(prefix + [category, score["accuracy"], score["correct_count"], score["total_count"]])
        writer.writerow(prefix + ["full_benchmark_overall", metrics["official_overall_accuracy"], "", ""])
        writer.writerow(prefix + ["bfcl_aggregate_missing_categories_zero", overall, "", ""])
    return BFCLReport(json_path=json_path, csv_path=csv_path, metrics=metrics)
