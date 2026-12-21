"""Provide the CLI for reproducible official BFCL runs."""

import argparse
import json
import sys
from pathlib import Path

from .llm_evaluator import BFCLImportError, BFCLUnavailable, run_bfcl
from .schemas import BFCLConfig, DEFAULT_CATEGORIES


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run official BFCL against an OpenRouter free model")
    parser.add_argument("--provider", default="openrouter")
    parser.add_argument("--model", required=True, help="OpenRouter model ID ending in :free")
    parser.add_argument(
        "--categories", default=",".join(DEFAULT_CATEGORIES), help="Comma-separated official BFCL categories"
    )
    parser.add_argument("--samples", type=int, default=1, help="Samples per category; 0 runs full categories")
    parser.add_argument("--timeout", type=float, default=60.0, help="Per-request timeout in seconds")
    parser.add_argument(
        "--output-dir", type=Path,
        default=Path(__file__).resolve().parent / "reports",
    )
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    categories = tuple(item.strip() for item in args.categories.split(",") if item.strip())
    config = BFCLConfig(
        provider=args.provider, model=args.model, categories=categories,
        samples_per_category=args.samples, timeout_seconds=args.timeout,
        output_dir=args.output_dir,
    )
    try:
        report = run_bfcl(config)
    except BFCLImportError as exc:
        print(f"BFCL evaluation unavailable [{exc.category}]: {exc}", file=sys.stderr)
        print(f"Original exception: {type(exc.original).__name__}: {exc.original}", file=sys.stderr)
        if exc.trace:
            print("Original traceback:\n" + exc.trace, file=sys.stderr)
        return 2
    except (BFCLUnavailable, RuntimeError, ValueError) as exc:
        print(f"BFCL evaluation unavailable: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({"json": str(report.json_path), "csv": str(report.csv_path), "metrics": report.metrics}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
