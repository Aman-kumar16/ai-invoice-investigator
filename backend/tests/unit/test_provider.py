from unittest.mock import patch

from invoice_investigator.infrastructure import gemini


def test_client_configuration(monkeypatch):
    # Both workflows select the configured model and keep retries under worker control.
    monkeypatch.setenv("GEMINI_MODEL", "custom-test-model")
    assert gemini.model_name() == "custom-test-model"
    with patch.object(gemini.genai, "Client") as provider:
        gemini.client("test-only", 25000)
        options = provider.call_args.kwargs["http_options"]
        assert options.timeout == 25000
        assert options.retry_options.attempts == 1
