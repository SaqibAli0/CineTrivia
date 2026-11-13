"""Key-safe JSON GET helper shared by the TMDB and TVmaze clients.

Mirrors the TypeScript clients (`src/lib/tmdb-client.ts`, `src/lib/tvmaze-client.ts`):
- escalating per-attempt timeout (60%, 100%, 140% of the configured base),
- HTTP 429 backs off and retries,
- a real HTTP error is raised immediately (never retried as a network fault),
- network failure after all attempts raises `Unreachable` instead of an
  `HttpStatusError`, so "upstream down" stays distinguishable from "no match".

Error messages/log lines contain the endpoint path only. Request URLs carry API
keys, so they are never included.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any

import httpx

from ..config import get_settings
from ..errors import Unreachable

logger = logging.getLogger("app.http")

DEFAULT_MAX_ATTEMPTS = 3


class HttpStatusError(Exception):
    """A real HTTP response with an error status (404, 401, 429 exhausted, ...)."""

    def __init__(self, status: int, endpoint: str, source: str) -> None:
        super().__init__(f"{source} request failed ({status}) for {endpoint}")
        self.status = status
        self.endpoint = endpoint
        self.source = source


def response_is_ok(response: httpx.Response) -> bool:
    return 200 <= response.status_code < 300


async def get_json(
    base_url: str,
    endpoint: str,
    *,
    source: str,
    params: dict[str, str] | None = None,
    headers: dict[str, str] | None = None,
    max_attempts: int = DEFAULT_MAX_ATTEMPTS,
) -> Any:
    """GET `base_url + endpoint` and parse JSON, with retries."""
    timeout_base = get_settings().upstream_timeout_seconds
    url = f"{base_url}{endpoint}"

    last_error: Exception | None = None
    for attempt in range(max_attempts):
        attempt_timeout = timeout_base * (0.6 + attempt * 0.4)
        try:
            async with httpx.AsyncClient(timeout=attempt_timeout) as client:
                response = await client.get(url, params=params, headers=headers)

            if response.status_code == 429:
                # Rate limited — brief backoff, then retry.
                await asyncio.sleep(attempt + 1)
                continue

            if not response_is_ok(response):
                raise HttpStatusError(response.status_code, endpoint, source)

            return response.json()
        except HttpStatusError:
            raise
        except Exception as error:  # network-level (reset / DNS / timeout)
            last_error = error
            if attempt < max_attempts - 1:
                await asyncio.sleep(0.4 * (attempt + 1))

    cause = _safe_cause(last_error)
    logger.warning("%s %s unreachable (%s)", source, endpoint, cause)
    raise Unreachable(source, endpoint)


def _safe_cause(error: Exception | None) -> str:
    """Error class only — httpx messages can embed the full URL."""
    return type(error).__name__ if error else "unknown"
