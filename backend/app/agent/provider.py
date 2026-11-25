from typing import Protocol, Any
from huggingface_hub import InferenceClient
from app.core.config import settings


class Provider(Protocol):
    def complete(self, **kwargs) -> Any: ...


class HuggingFaceProvider:
    def __init__(self):
        if not settings.hf_token:
            raise RuntimeError("HF_TOKEN non configuré")
        self.client = InferenceClient(api_key=settings.hf_token, timeout=60)

    def complete(self, **kwargs):
        return self.client.chat.completions.create(model=settings.hf_model, **kwargs)
