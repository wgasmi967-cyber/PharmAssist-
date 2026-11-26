from typing import Protocol, Any
from huggingface_hub import InferenceClient
from openai import OpenAI
from app.core.config import settings

OPENROUTER_FREE_MODEL = "openrouter/free"


class Provider(Protocol):
    def complete(self, **kwargs) -> Any: ...


class HuggingFaceProvider:
    def __init__(self):
        if not settings.hf_token:
            raise RuntimeError("HF_TOKEN non configuré")
        self.client = InferenceClient(api_key=settings.hf_token, timeout=60)

    def complete(self, **kwargs):
        return self.client.chat.completions.create(model=settings.hf_model, **kwargs)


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
        return self.client.chat.completions.create(model=settings.llm_model, **kwargs)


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
