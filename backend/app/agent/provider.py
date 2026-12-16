import logging
from time import perf_counter
from typing import Protocol, Any
from huggingface_hub import InferenceClient
from openai import OpenAI
from app.core.config import settings

OPENROUTER_FREE_MODEL = "openrouter/free"
logger = logging.getLogger("uvicorn.error.pharmassist.provider")


def _complete_with_diagnostics(provider, model, call, kwargs):
    phase = "tool_round" if kwargs.get("tools") else "final_summary"
    started = perf_counter()
    try:
        result = call(model=model, **kwargs)
    except Exception as exc:
        response = getattr(exc, "response", None)
        logger.warning(
            "AI provider call failed provider=%s model=%s phase=%s duration_ms=%.1f "
            "error_type=%s upstream_status=%s upstream_code=%s request_id=%s",
            provider, model, phase, (perf_counter() - started) * 1000,
            type(exc).__name__, getattr(exc, "status_code", None) or getattr(response, "status_code", None),
            getattr(exc, "code", None), getattr(exc, "request_id", None),
        )
        raise
    choices = getattr(result, "choices", None) or []
    logger.info(
        "AI provider call completed provider=%s model=%s phase=%s duration_ms=%.1f "
        "finish_reason=%s tool_calls=%s",
        provider, model, phase, (perf_counter() - started) * 1000,
        getattr(choices[0], "finish_reason", None) if choices else None,
        len(getattr(getattr(choices[0], "message", None), "tool_calls", None) or []) if choices else 0,
    )
    return result


class Provider(Protocol):
    def complete(self, **kwargs) -> Any: ...


class HuggingFaceProvider:
    def __init__(self):
        if not settings.hf_token:
            raise RuntimeError("HF_TOKEN non configuré")
        self.client = InferenceClient(api_key=settings.hf_token, timeout=60)

    def complete(self, **kwargs):
        return _complete_with_diagnostics("huggingface", settings.hf_model,
                                          self.client.chat.completions.create, kwargs)


class OpenRouterProvider:
    def __init__(self):
        error = provider_configuration_error()
        if error:
            raise RuntimeError(error)
        self.client = OpenAI(
            base_url=settings.llm_base_url,
            api_key=settings.llm_api_key,
            timeout=60,
            max_retries=0,
        )

    def complete(self, **kwargs):
        extra_body = dict(kwargs.pop("extra_body", {}) or {})
        extra_body["provider"] = {"allow_fallbacks": False}
        kwargs["extra_body"] = extra_body
        return _complete_with_diagnostics("openrouter", settings.llm_model,
                                          self.client.chat.completions.create, kwargs)


def provider_configuration_error() -> str | None:
    provider = settings.llm_provider.strip().lower()
    if provider == "huggingface":
        return None if settings.hf_token else "HF_TOKEN non configuré"
    if provider == "openrouter":
        if not settings.llm_api_key:
            return "LLM_API_KEY non configuré"
        if not settings.llm_model:
            return "LLM_MODEL non configuré"
        if settings.llm_model != OPENROUTER_FREE_MODEL and not settings.llm_model.endswith(":free"):
            return "LLM_MODEL doit être openrouter/free ou un identifiant OpenRouter se terminant par :free"
        if not settings.llm_base_url:
            return "LLM_BASE_URL non configuré"
        return None
    return "LLM_PROVIDER doit être huggingface ou openrouter"


def configured_model() -> str:
    provider = settings.llm_provider.strip().lower()
    if provider == "openrouter":
        return settings.llm_model
    if provider == "huggingface":
        return settings.hf_model
    return ""
