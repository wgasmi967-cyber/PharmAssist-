"""Aggregate official BFCL scores and inference telemetry."""

import csv
import json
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
        category = path.stem.removeprefix("BFCL_v4_").removesuffix("_score")
        scores[category] = {
            "accuracy": rows[0]["accuracy"],
            "correct_count": rows[0].get("correct_count"),
            "total_count": rows[0].get("total_count"),
        }
    return scores


def _official_overall(score_dir: Path, alias: str) -> float | str | None:
    path = score_dir / "data_overall.csv"
    if not path.exists():
        return None
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if row.get("Model") in {alias, alias.replace("_", "/")}:
                value = row.get("Overall Acc")
                try:
                    return float(value)
                except (TypeError, ValueError):
                    return value
    return None


def build_report(config: BFCLConfig, bfcl_version: str, alias: str) -> BFCLReport:
    """Read BFCL-generated artifacts and write PharmAssist metadata reports."""
    config = config.validate()
    root = config.output_dir
    result_dir = root / "result" / alias
    score_dir = root / "score"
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

    invalid_count = 0
    scored_count = 0
    for path in score_dir.joinpath(alias).rglob("*_score.json"):
        rows = _read_json_lines(path)[1:]
        scored_count += len(rows)
        invalid_count += sum(1 for row in rows if row.get("valid") is False)

    metrics = {
        "benchmark": "BFCL",
        "benchmark_version": bfcl_version,
        "execution_date": datetime.now(timezone.utc).isoformat(),
        "model_id": config.model,
        "provider": config.provider,
        "request_timeout_seconds": config.timeout_seconds,
        "categories": list(config.categories),
        "samples_per_category": config.samples_per_category,
        "limited_subset": config.samples_per_category > 0,
        "official_accuracy_by_category": scores,
        "official_overall_accuracy": _official_overall(score_dir, alias),
        "invalid_tool_call_rate": (invalid_count / scored_count) if scored_count else None,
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
        writer.writerow(["category", "accuracy", "correct_count", "total_count"])
        for category, score in scores.items():
            writer.writerow([category, score["accuracy"], score["correct_count"], score["total_count"]])
        writer.writerow(["overall_official", metrics["official_overall_accuracy"], "", ""])
    return BFCLReport(json_path=json_path, csv_path=csv_path, metrics=metrics)
