"""Run official BFCL evaluation against an isolated OpenRouter model adapter."""

import json
import importlib
import os
import sys
import time
import traceback
from contextlib import contextmanager
from dataclasses import dataclass
from types import SimpleNamespace
from types import ModuleType

from openai import OpenAI

from app.core.config import settings

from .metrics import build_report
from .schemas import BFCLConfig, BFCLReport

BFCL_MODEL_ALIAS = "pharmassist-openrouter-FC"


class BFCLUnavailable(RuntimeError):
    """Base error for unavailable or incompatible official BFCL imports."""


class BFCLImportError(BFCLUnavailable):
    """Import failure retaining category, original exception and traceback."""

    def __init__(self, category: str, message: str, original: Exception, trace: str):
        self.category = category
        self.original = original
        self.trace = trace
        super().__init__(message)


@contextmanager
def _utf8_console():
    """Keep BFCL's Unicode diagnostics from masking provider errors on Windows."""
    streams = [stream for stream in (sys.stdout, sys.stderr) if hasattr(stream, "reconfigure")]
    previous = [(stream, stream.encoding, getattr(stream, "errors", None)) for stream in streams]
    try:
        for stream, _, _ in previous:
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
        yield
    finally:
        for stream, encoding, errors in previous:
            kwargs = {"encoding": encoding} if encoding else {}
            if errors:
                kwargs["errors"] = errors
            stream.reconfigure(**kwargs)


def _registry_compatibility_shim() -> ModuleType:
    """Create minimal BFCL registry needed by official runner for one custom model.

    BFCL 2025.12.17 eagerly imports every provider handler while constructing its
    registry. Its Qwen handler imports optional ``soundfile`` even when evaluating
    an OpenAI-compatible model. Shim only registry symbols; official dataset,
    generation, and scoring modules remain unchanged.
    """
    module_name = "bfcl_eval.constants.model_config"
    module = ModuleType(module_name)

    @dataclass
    class ModelConfig:
        model_name: str
        display_name: str
        url: str
        org: str
        license: str
        model_handler: object
        input_price: float | None = None
        output_price: float | None = None
        is_fc_model: bool = True
        underscore_to_dot: bool = False

    module.ModelConfig = ModelConfig
    module.MODEL_CONFIG_MAPPING = {}
    sys.modules[module_name] = module
    return module


def _load_bfcl():
    """Load BFCL symbols, classifying package, dependency and API failures."""
    module_name = "bfcl_eval.constants.model_config"
    used_shim = False
    try:
        try:
            importlib.import_module(module_name)
        except ModuleNotFoundError as exc:
            # Known BFCL packaging issue: unrelated Qwen handler requires optional
            # soundfile. Avoid that handler while retaining official evaluator code.
            if exc.name != "soundfile":
                raise
            _registry_compatibility_shim()
            used_shim = True

        from bfcl_eval import _llm_response_generation as generation
        from bfcl_eval.constants.model_config import MODEL_CONFIG_MAPPING, ModelConfig
        from bfcl_eval.eval_checker import eval_runner
        from bfcl_eval.utils import load_dataset_entry
        from bfcl_eval.model_handler.api_inference.openai_completion import OpenAICompletionsHandler
    except ModuleNotFoundError as exc:
        if exc.name == "bfcl_eval":
            category = "missing-package"
            message = "bfcl-eval is not installed in the active Python environment"
        elif exc.name and exc.name.startswith("bfcl_eval"):
            category = "api-incompatibility"
            message = f"Installed bfcl-eval does not expose expected module: {exc.name}"
        else:
            category = "internal-dependency"
            message = f"BFCL import requires missing dependency: {exc.name or exc}"
        raise BFCLImportError(category, message, exc, traceback.format_exc()) from exc
    except ImportError as exc:
        raise BFCLImportError(
            "api-incompatibility" if not used_shim else "internal-dependency",
            f"BFCL import failed: {exc}", exc, traceback.format_exc(),
        ) from exc
    except OSError as exc:
        raise BFCLImportError(
            "platform-error", f"BFCL import failed at platform boundary: {exc}", exc,
            traceback.format_exc(),
        ) from exc

    required = {
        "generation.main": getattr(generation, "main", None),
        "generation.parse_test_category_argument": getattr(generation, "parse_test_category_argument", None),
        "eval_runner.main": getattr(eval_runner, "main", None),
        "OpenAICompletionsHandler": OpenAICompletionsHandler,
    }
    missing = [name for name, value in required.items() if value is None]
    if missing:
        original = AttributeError(f"Missing BFCL symbols: {', '.join(missing)}")
        raise BFCLImportError(
            "api-incompatibility", str(original), original, "".join(traceback.format_stack())
        ) from original
    return generation, eval_runner, load_dataset_entry, MODEL_CONFIG_MAPPING, ModelConfig, OpenAICompletionsHandler


def _select_ids(categories, samples, load_dataset_entry):
    selected = {}
    for category in categories:
        entries = load_dataset_entry(
            category, include_prereq=False, include_language_specific_hint=False
        )
        selected[category] = [entry["id"] for entry in entries[:samples]] if samples else [
            entry["id"] for entry in entries
        ]
    return selected


def run_bfcl(config: BFCLConfig) -> BFCLReport:
    """Generate and score official BFCL responses; never invokes PharmAssist tools."""
    config = config.validate()
    if not settings.llm_api_key:
        raise RuntimeError("LLM_API_KEY non configuré")
    if not settings.llm_base_url:
        raise RuntimeError("LLM_BASE_URL non configuré")

    previous_env = {
        "BFCL_PROJECT_ROOT": os.environ.get("BFCL_PROJECT_ROOT"),
        "OPENAI_API_KEY": os.environ.get("OPENAI_API_KEY"),
        "OPENAI_BASE_URL": os.environ.get("OPENAI_BASE_URL"),
    }
    config.output_dir.mkdir(parents=True, exist_ok=True)
    os.environ["BFCL_PROJECT_ROOT"] = str(config.output_dir)
    os.environ["OPENAI_API_KEY"] = settings.llm_api_key
    os.environ["OPENAI_BASE_URL"] = settings.llm_base_url
    model_mapping = None
    alias = BFCL_MODEL_ALIAS
    old_config = None
    try:
        generation, eval_runner, load_dataset_entry, model_mapping, model_config_cls, base_handler = _load_bfcl()

        # BFCL's leaderboard aggregation uses statistics.stdev, which raises for
        # the supported one-sample smoke run. Keep BFCL accuracy scoring intact;
        # define sample deviation as zero when only one latency observation exists.
        from bfcl_eval.eval_checker import eval_runner_helper

        original_stdev = eval_runner_helper.statistics.stdev
        eval_runner_helper.statistics.stdev = lambda values, *args, **kwargs: (
            0.0 if len(values) == 1 else original_stdev(values, *args, **kwargs)
        )

        # BFCL requires a registry entry. Alias keeps arbitrary OpenRouter IDs out of paths,
        # while ModelConfig.model_name remains the exact provider model ID.
        old_config = model_mapping.get(alias)

        class OpenRouterBFCLHandler(base_handler):
            request_timeout = config.timeout_seconds

            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.client = OpenAI(
                    api_key=settings.llm_api_key,
                    base_url=settings.llm_base_url,
                    timeout=self.request_timeout,
                    max_retries=0,
                )

            def _build_client_kwargs(self):
                parent_builder = getattr(super(), "_build_client_kwargs", None)
                kwargs = parent_builder() if parent_builder else {}
                kwargs["api_key"] = settings.llm_api_key
                kwargs["base_url"] = settings.llm_base_url
                kwargs["timeout"] = self.request_timeout
                kwargs["max_retries"] = 0
                return kwargs

            def generate_with_backoff(self, **kwargs):
                kwargs.pop("store", None)
                extra_body = dict(kwargs.pop("extra_body", {}) or {})
                extra_body["provider"] = {"allow_fallbacks": False}
                kwargs["extra_body"] = extra_body
                started = time.perf_counter()
                response = self.client.chat.completions.create(**kwargs)
                return response, time.perf_counter() - started

        model_mapping[alias] = model_config_cls(
            model_name=config.model,
            display_name=f"PharmAssist OpenRouter ({config.model})",
            url=settings.llm_base_url,
            org="OpenRouter",
            license="Unknown",
            model_handler=OpenRouterBFCLHandler,
            input_price=None,
            output_price=None,
            is_fc_model=True,
            underscore_to_dot=True,
        )

        categories = list(config.categories)
        available = set(generation.parse_test_category_argument(categories))
        unknown = [category for category in categories if category not in available]
        if unknown:
            raise ValueError(f"Unsupported BFCL category: {unknown[0]}")
        ids = _select_ids(categories, config.samples_per_category, load_dataset_entry)
        (config.output_dir / "test_case_ids_to_generate.json").write_text(
            json.dumps(ids, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        args = SimpleNamespace(
            model=[alias], test_category=categories, temperature=0.001,
            include_input_log=False, exclude_state_log=False, num_gpus=1,
            num_threads=1, gpu_memory_utilization=0.9, backend="vllm",
            skip_server_setup=True, local_model_path=None, result_dir="result",
            allow_overwrite=True, run_ids=True, enable_lora=False,
            max_lora_rank=None, lora_modules=None,
        )
        with _utf8_console():
            generation.main(args)
            eval_runner.main(
                [alias], categories, "result", "score",
                partial_eval=config.samples_per_category > 0,
            )
        version = __import__("importlib.metadata", fromlist=["version"]).version("bfcl-eval")
        return build_report(config, version, alias)
    finally:
        if model_mapping is not None:
            if old_config is None:
                model_mapping.pop(alias, None)
            else:
                model_mapping[alias] = old_config
        for key, value in previous_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        if "eval_runner_helper" in locals():
            eval_runner_helper.statistics.stdev = original_stdev
