"""Provider configuration shared by extraction and investigation."""

import os

from google import genai
from google.genai import types

from .gemini_budget import reserve_request


def model_name() -> str:
    return os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")


def generate_content(
    provider: genai.Client, *, model: str, contents: str, config: types.GenerateContentConfig
) -> types.GenerateContentResponse:
    reserve_request()
    return provider.models.generate_content(model=model, contents=contents, config=config)


def client(key: str, timeout_ms: int) -> genai.Client:
    # Retry decisions belong to each workflow.
    return genai.Client(
        api_key=key,
        http_options=types.HttpOptions(
            timeout=timeout_ms, retry_options=types.HttpRetryOptions(attempts=1)
        ),
    )
