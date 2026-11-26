"""Live, synthetic smoke test for the configured chat-completion provider."""
import json
import time

from app.agent.agent import chat
from app.agent.provider import (
    HuggingFaceProvider,
    OpenRouterProvider,
    configured_model,
    provider_configuration_error,
)
from app.core.config import settings


TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "lookup_synthetic_number",
            "description": "Retourne la valeur synthétique fixe du test.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "double_synthetic_number",
            "description": "Double la valeur synthétique fournie.",
            "parameters": {
                "type": "object",
                "properties": {"value": {"type": "integer"}},
                "required": ["value"],
            },
        },
    },
]


class SyntheticDispatcher:
    role = "employee"
    employee = "Utilisateur synthétique"
    repository = None
    schemas = TOOLS

    def execute_json(self, name, arguments):
        if name == "lookup_synthetic_number" and arguments == {}:
            return json.dumps({"value": 21})
        if name == "double_synthetic_number" and arguments == {"value": 21}:
            return json.dumps({"result": 42})
        raise ValueError("Synthetic tool received unexpected arguments")


class MeasuredProvider:
    def __init__(self, provider):
        self.provider = provider
        self.requests = []
        self.responses = []
        self.api_calls = 0
        self.latency_seconds = 0.0
        self.input_tokens = 0
        self.output_tokens = 0
        self.has_usage = True
        self.actual_models = []

    def complete(self, **kwargs):
        self.requests.append(kwargs)
        self.api_calls += 1
        started = time.perf_counter()
        try:
            response = self.provider.complete(**kwargs)
        finally:
            self.latency_seconds += time.perf_counter() - started
        self.responses.append(response)
        model = getattr(response, "model", None)
        if model and model not in self.actual_models:
            self.actual_models.append(model)
        usage = getattr(response, "usage", None)
        if usage is None:
            self.has_usage = False
        else:
            prompt_tokens = getattr(usage, "prompt_tokens", None)
            completion_tokens = getattr(usage, "completion_tokens", None)
            if prompt_tokens is None or completion_tokens is None:
                self.has_usage = False
            else:
                self.input_tokens += prompt_tokens
                self.output_tokens += completion_tokens
        return response


def print_metrics(measured):
    print(f"Actual model: {', '.join(measured.actual_models) if measured.actual_models else 'not reported'}")
    print(f"Response latency: {measured.latency_seconds:.2f}s total")
    print(f"Input tokens: {measured.input_tokens if measured.has_usage else 'not reported'}")
    print(f"Output tokens: {measured.output_tokens if measured.has_usage else 'not reported'}")
    print(f"API calls: {measured.api_calls}")


def main():
    configuration_error = provider_configuration_error()
    if configuration_error:
        print(f"Configuration error: {configuration_error}")
        return 2

    provider = (
        OpenRouterProvider()
        if settings.llm_provider.strip().lower() == "openrouter"
        else HuggingFaceProvider()
    )
    measured = MeasuredProvider(provider)
    print(f"Configured provider: {settings.llm_provider}")
    print(f"Configured model: {configured_model()}")

    try:
        answer, actions, _ = chat(
            measured,
            SyntheticDispatcher(),
            [],
            "En français, consulte d'abord la valeur synthétique, puis utilise un second appel d'outil pour la doubler. Termine par une phrase commençant exactement par « Résultat : » et contenant le résultat.",
        )
    except Exception as exc:
        response = getattr(exc, "response", None)
        status = getattr(response, "status_code", None)
        print(f"API connectivity: FAIL ({type(exc).__name__}, upstream_status={status})")
        print_metrics(measured)
        if status == 429:
            print("Rate limit/quota: wait before retrying; this test does not retry.")
        elif status in {400, 402, 404, 422}:
            print("Model/request: verify the free model ID and its tool-calling support.")
        return 1

    expected_names = ["lookup_synthetic_number", "double_synthetic_number"]
    tool_names = [action["outil"] for action in actions]
    has_multiple_rounds = len(measured.requests) >= 3 and len(actions) >= 2
    tool_result = None
    if len(measured.requests) > 1:
        tool_result = next(
            (item for item in measured.requests[1]["messages"] if item.get("role") == "tool"),
            None,
        )
    first_tool_calls = getattr(measured.responses[0].choices[0].message, "tool_calls", None)
    first_call_id = first_tool_calls[0].id if first_tool_calls else None
    call_id_preserved = bool(tool_result and tool_result.get("tool_call_id") == first_call_id)
    tool_result_preserved = bool(
        tool_result and json.loads(tool_result["content"]) == {"value": 21}
    )
    correct_results = (
        tool_names[:2] == expected_names
        and actions[0]["resultat"] == {"value": 21}
        and actions[1]["arguments"] == {"value": 21}
        and actions[1]["resultat"] == {"result": 42}
        and call_id_preserved
        and tool_result_preserved
    )
    french_answer = answer.strip().lower().startswith("résultat :") and "42" in answer

    checks = {
        "API connectivity/model response": bool(measured.responses),
        "native function calling": bool(actions),
        "tool result and call ID preserved": correct_results,
        "multi-round tool calling": has_multiple_rounds,
        "French final response": french_answer,
    }
    print_metrics(measured)
    print(f"Tool calls: {len(actions)}")
    print(f"Final response: {answer}")
    for label, passed in checks.items():
        print(f"{label}: {'PASS' if passed else 'FAIL'}")
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
