"""Tests for the AI provider module."""

import os
from siteveriq.ai_provider import is_configured, ask, _default_model


class TestIsConfigured:
    def test_not_configured(self):
        os.environ.pop("AI_PROVIDER", None)
        os.environ.pop("AI_API_KEY", None)
        assert is_configured() is False

    def test_provider_only(self):
        os.environ["AI_PROVIDER"] = "anthropic"
        os.environ.pop("AI_API_KEY", None)
        assert is_configured() is False
        os.environ.pop("AI_PROVIDER", None)

    def test_key_only(self):
        os.environ.pop("AI_PROVIDER", None)
        os.environ["AI_API_KEY"] = "test-key"
        assert is_configured() is False
        os.environ.pop("AI_API_KEY", None)

    def test_both(self):
        os.environ["AI_PROVIDER"] = "openai"
        os.environ["AI_API_KEY"] = "test-key"
        assert is_configured() is True
        os.environ.pop("AI_PROVIDER", None)
        os.environ.pop("AI_API_KEY", None)


class TestDefaultModel:
    def test_anthropic(self):
        assert "claude" in _default_model("anthropic")

    def test_openai(self):
        assert "gpt" in _default_model("openai")

    def test_google(self):
        assert "gemini" in _default_model("google")

    def test_unknown(self):
        assert _default_model("unknown") == ""


class TestAsk:
    def test_no_provider(self):
        os.environ.pop("AI_PROVIDER", None)
        os.environ.pop("AI_API_KEY", None)
        result = ask("what is XSS?")
        assert result is None

    def test_unknown_provider(self):
        os.environ["AI_PROVIDER"] = "nonexistent"
        os.environ["AI_API_KEY"] = "test"
        result = ask("what is XSS?")
        assert result is None
        os.environ.pop("AI_PROVIDER", None)
        os.environ.pop("AI_API_KEY", None)
