"""Gemini access via `google-genai` (primary model → fallback model).

Mirrors `generateWithFallback` in `src/ai/flows/movie-recommendation.ts`:
try `gemini-2.5-flash`, on *any* failure try `gemini-2.5-flash-lite`, and raise
`UpstreamError` (→ HTTP 503) when both fail. A single request carries a hard
deadline (`AI_REQUEST_TIMEOUT_SECONDS`, default 25s) so the Next.js proxy can
stay inside the Netlify function budget; the remaining budget shrinks between
the two attempts instead of restarting.

Nothing here logs prompts, keys or response bodies — only model ids and
exception class names.
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import TypeVar

from google import genai
from google.genai import types
from pydantic import BaseModel

from ..config import FALLBACK_MODEL, PRIMARY_MODEL, get_settings
from ..errors import RateLimitedError, UpstreamError

logger = logging.getLogger("app.gemini")

SchemaT = TypeVar("SchemaT", bound=BaseModel)

_client: genai.Client | None = None
_client_api_key: str | None = None


def _get_client() -> genai.Client:
    global _client, _client_api_key
    settings = get_settings()
    if not settings.gemini_api_key:
        raise UpstreamError()
    if _client is None or _client_api_key != settings.gemini_api_key:
        _client = genai.Client(
            api_key=settings.gemini_api_key,
            http_options=types.HttpOptions(
                # Structured output (JSON mode + response_schema) is only
                # available on v1beta; the SDK defaults to v1 and would fail
                # with 400 INVALID_ARGUMENT.
                api_version="v1beta",
                timeout=int(settings.request_timeout_seconds * 1000),
            ),
        )
        _client_api_key = settings.gemini_api_key
    return _client


async def _generate_once(
    client: genai.Client, model: str, prompt: str, schema: type[SchemaT], timeout: float
) -> SchemaT:
    response = await asyncio.wait_for(
        client.aio.models.generate_content(
            model=model,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=schema,
            ),
        ),
        timeout=timeout,
    )

    parsed = getattr(response, "parsed", None)
    if isinstance(parsed, schema):
        return parsed

    text = getattr(response, "text", None)
    if not text:
        raise ValueError("empty model response")
    return schema.model_validate_json(text)


async def generate_json(*, prompt: str, schema: type[SchemaT]) -> SchemaT:
    """Structured generation with primary→fallback and one shared deadline."""
    settings = get_settings()
    client = _get_client()
    deadline = time.monotonic() + settings.request_timeout_seconds
    rate_limited = False

    for model in (PRIMARY_MODEL, FALLBACK_MODEL):
        remaining = deadline - time.monotonic()
        if remaining <= 1.0:
            break
        try:
            return await _generate_once(client, model, prompt, schema, remaining)
        except Exception as error:
            # Class name only: SDK errors can embed the full request URL.
            logger.warning("Model %s failed (%s)", model, type(error).__name__)
            # Last attempt wins: a 429 on the primary followed by a timeout on
            # the fallback really is an upstream outage, not a quota wall.
            rate_limited = _is_rate_limit(error)

    if rate_limited:
        raise RateLimitedError()
    raise UpstreamError()


def _is_rate_limit(error: Exception) -> bool:
    """google-genai puts the HTTP status on `.code` (int) / `.status` (str)."""
    return getattr(error, "code", None) == 429 or getattr(error, "status", None) == "RESOURCE_EXHAUSTED"
