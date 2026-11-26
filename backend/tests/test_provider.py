import unittest
from unittest.mock import patch

from app.agent.provider import OpenRouterProvider, configured_model, provider_configuration_error
from app.core.config import settings


class OpenRouterProviderTests(unittest.TestCase):
    def setUp(self):
        self.settings = patch.multiple(
            settings,
            llm_provider="openrouter",
            llm_base_url="https://openrouter.ai/api/v1",
            llm_api_key="test-key",
            llm_model="provider/example:free",
        )
        self.settings.start()
        self.addCleanup(self.settings.stop)

    @patch("app.agent.provider.OpenAI")
    def test_uses_openai_sdk_with_configured_endpoint_and_native_tools(self, openai_client):
        expected = object()
        openai_client.return_value.chat.completions.create.return_value = expected
        provider = OpenRouterProvider()
        tools = [{"type": "function", "function": {"name": "synthetic", "parameters": {"type": "object"}}}]

        response = provider.complete(messages=[{"role": "user", "content": "Test"}], tools=tools)

        openai_client.assert_called_once_with(
            base_url="https://openrouter.ai/api/v1",
            api_key="test-key",
            timeout=60,
            max_retries=0,
        )
        openai_client.return_value.chat.completions.create.assert_called_once_with(
            model="provider/example:free",
            messages=[{"role": "user", "content": "Test"}],
            tools=tools,
            extra_body={"provider": {"allow_fallbacks": False}},
        )
        self.assertIs(response, expected)

    def test_rejects_paid_or_unspecified_model_without_falling_back(self):
        settings.llm_model = "provider/example"
        self.assertIn(":free", provider_configuration_error())
        with self.assertRaisesRegex(RuntimeError, ":free"):
            OpenRouterProvider()

        settings.llm_model = ""
        self.assertIn("LLM_MODEL", provider_configuration_error())

    def test_reports_selected_model_without_api_credentials(self):
        settings.llm_model = "openrouter/free"
        settings.llm_api_key = ""
        self.assertEqual(configured_model(), "openrouter/free")
        self.assertIn("LLM_API_KEY", provider_configuration_error())


if __name__ == "__main__":
    unittest.main()
