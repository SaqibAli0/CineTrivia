"""Typed errors and their wire representation.

Every error the service returns has the same envelope:

    {"error": {"code": "UPSTREAM", "message": "Upstream service unavailable."}}

Rules (see docs/plan Phase 1):
- upstream failure  -> 503 UPSTREAM
- model quota/rate -> 429 RATE_LIMITED
- bad input         -> 422 INVALID_INPUT
- missing/bad token -> 401 UNAUTHORIZED
- anything else     -> 500 INTERNAL

Messages are FIXED strings. Upstream URLs, API keys and raw exception text are
logged (safely, endpoint-only) but never put in a response body.
"""

from __future__ import annotations


class ApiError(Exception):
    """Base class for errors that map onto the documented envelope."""

    status_code: int = 500
    code: str = "INTERNAL"
    message: str = "Internal error."

    def __init__(self, message: str | None = None) -> None:
        super().__init__(message or self.message)
        if message:
            self.message = message


class UpstreamError(ApiError):
    """An upstream (Gemini/TMDB/TVmaze/Tavily) failed."""

    status_code = 503
    code = "UPSTREAM"
    message = "Upstream service unavailable."


class RateLimitedError(ApiError):
    """Every model attempt was refused for quota/rate reasons.

    Kept distinct from `UpstreamError` because it is not a port defect and it is
    not the caller's input either: the Next.js `friendlyError` already maps a 429
    onto its "too many requests" copy, so surfacing 429 here keeps behaviour
    identical to what the Genkit flow produced.
    """

    status_code = 429
    code = "RATE_LIMITED"
    message = "Model quota exceeded."


class UnauthorizedError(ApiError):
    """Missing or wrong bearer token."""

    status_code = 401
    code = "UNAUTHORIZED"
    message = "Unauthorized."


class Unreachable(Exception):
    """Upstream host could not be reached (DNS/reset/timeout).

    Distinct from "no match": callers must keep the AI's pick instead of
    discarding it when the verification source is merely down. Mirrors
    `TMDBUnreachableError` / `TVmazeUnreachableError` in TypeScript.
    """

    def __init__(self, source: str, endpoint: str) -> None:
        super().__init__(f"{source} unreachable for {endpoint}")
        self.source = source
        self.endpoint = endpoint
