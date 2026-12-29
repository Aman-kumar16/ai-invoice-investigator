"""Provider configuration shared by extraction and investigation."""

import logging
import os

import httpx
from google import genai
from google.genai import errors, types

from ..extraction.errors import ExtractionDeferred, ExtractionError, TransientExtractionError
from .gemini_budget import GeminiDailyLimit, GeminiLimitReached, GeminiMinuteLimit, reserve_request
from .storage import retry_after

log = logging.getLogger(__name__)


def model_name() -> str:
    return os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")


def generate_content(
    provider: genai.Client, *, model: str, contents: str, config: types.GenerateContentConfig
) -> types.GenerateContentResponse:
    reserve_request()
    return provider.models.generate_content(model=model, contents=contents, config=config)


def generate_v1(
    provider: genai.Client, *, contents: types.ContentListUnion, config: types.GenerateContentConfig
) -> types.GenerateContentResponse:
    try:
        reserve_request(v1=True)
        return provider.models.generate_content(
            model=model_name(), contents=contents, config=config
        )
    except (GeminiDailyLimit, GeminiMinuteLimit) as exc:
        raise ExtractionDeferred(exc.retry_at) from None
    except GeminiLimitReached as exc:
        raise ExtractionError(str(exc)) from None
    except httpx.TransportError:
        raise TransientExtractionError("Gemini is temporarily unavailable.") from None
    except errors.APIError as exc:
        if exc.code in (408, 429) or isinstance(exc, errors.ServerError):
            headers = getattr(getattr(exc, "response", None), "headers", None) or {}
            raise TransientExtractionError(
                "Gemini is temporarily unavailable.",
                retry_at=retry_after(headers.get("Retry-After")),
            ) from None
        reason = (
            "schema too complex"
            if "too many states" in str(exc.message)
            else "provider rejected request"
        )
        log.warning("Gemini request rejected: HTTP %s (%s)", exc.code, reason)
        raise ExtractionError("Gemini rejected the request.") from None
    except (ValueError, TypeError):
        raise ExtractionError("Gemini configuration or request is invalid.") from None


def client(key: str, timeout_ms: int) -> genai.Client:
    # Retry decisions belong to each workflow.
    return genai.Client(
        api_key=key,
        http_options=types.HttpOptions(
            timeout=timeout_ms, retry_options=types.HttpRetryOptions(attempts=1)
        ),
    )
