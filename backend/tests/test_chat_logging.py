import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch

from fastapi import HTTPException

from app.api.chat import send_chat
from app.schemas.requests import ChatRequest


class ChatFailureLogging(unittest.TestCase):
    def test_logs_safe_failure_details_without_exception_payload(self):
        secret = "hf_token_sensitive_value"
        prompt = "private employee prompt"
        error = RuntimeError(f"request failed with {secret}; submitted {prompt}")
        error.response = NS(status_code=401)
        db = NS(info={"actor": {}}, scalar=lambda *_args, **_kwargs: NS(conversation=[]))
        dispatcher = NS(repository=NS(db=db))
        request = NS(state=NS(login_session=NS(token_hash="session-secret", conversation=[])))

        with patch("app.api.chat.settings.llm_provider", "huggingface"):
            with patch("app.api.chat.settings.hf_token", "configured"):
                with patch("app.api.chat.HuggingFaceProvider"):
                    with patch("app.api.chat.chat", side_effect=error):
                        with self.assertLogs("app.api.chat", level="ERROR") as captured:
                            with self.assertRaises(HTTPException) as raised:
                                send_chat(ChatRequest(message=prompt), request, dispatcher)

        self.assertEqual(raised.exception.status_code, 502)
        self.assertIn("RuntimeError", captured.output[0])
        self.assertIn("upstream_status=401", captured.output[0])
        for sensitive_value in (secret, prompt, "session-secret"):
            self.assertNotIn(sensitive_value, captured.output[0])

    def test_rate_limit_is_reported_without_exposing_provider_details(self):
        error = RuntimeError("upstream rate limit details")
        error.status_code = 429
        db = NS(info={"actor": {}}, scalar=lambda *_args, **_kwargs: NS(conversation=[]))
        dispatcher = NS(repository=NS(db=db))
        request = NS(state=NS(login_session=NS(token_hash="session-secret", conversation=[])))

        with patch("app.api.chat.settings.llm_provider", "huggingface"):
            with patch("app.api.chat.settings.hf_token", "configured"):
                with patch("app.api.chat.HuggingFaceProvider"):
                    with patch("app.api.chat.chat", side_effect=error):
                        with self.assertRaises(HTTPException) as raised:
                            send_chat(ChatRequest(message="Test"), request, dispatcher)

        self.assertEqual(raised.exception.status_code, 503)
        self.assertIn("temporairement limité", raised.exception.detail)
        self.assertNotIn("upstream rate limit details", raised.exception.detail)


if __name__ == "__main__":
    unittest.main()
