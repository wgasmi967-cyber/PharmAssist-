"""Define BFCL evaluation configuration and report schemas."""

from dataclasses import dataclass
from pathlib import Path


DEFAULT_CATEGORIES = (
    "simple_python",
    "multiple",
    "parallel",
    "parallel_multiple",
    "irrelevance",
    "live_relevance",
    "live_irrelevance",
    "multi_turn_base",
    "multi_turn_miss_param",
)


@dataclass(frozen=True)
class BFCLConfig:
    """Validated settings for one official BFCL run."""

    provider: str
    model: str
    categories: tuple[str, ...] = DEFAULT_CATEGORIES
    samples_per_category: int = 1
    timeout_seconds: float = 60.0
    output_dir: Path = Path(__file__).resolve().parent / "reports"

    def validate(self) -> "BFCLConfig":
        provider = self.provider.strip().lower()
        model = self.model.strip()
        if provider != "openrouter":
            raise ValueError("BFCL adapter currently supports provider 'openrouter' only")
        if not model:
            raise ValueError("A model ID is required")
        if model != "openrouter/free" and not model.endswith(":free"):
            raise ValueError("BFCL runs require an OpenRouter free model ID")
        categories = tuple(dict.fromkeys(c.strip() for c in self.categories if c.strip()))
        if not categories:
            raise ValueError("At least one BFCL category is required")
        if self.samples_per_category < 0:
            raise ValueError("samples_per_category must be >= 0 (0 means full category)")
        if self.timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be > 0")
        return BFCLConfig(
            provider=provider,
            model=model,
            categories=categories,
            samples_per_category=self.samples_per_category,
            timeout_seconds=self.timeout_seconds,
            output_dir=Path(self.output_dir).expanduser().resolve(),
        )


@dataclass(frozen=True)
class BFCLReport:
    """Paths and metrics produced by a BFCL run."""

    json_path: Path
    csv_path: Path
    metrics: dict
