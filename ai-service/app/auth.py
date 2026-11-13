"""Bearer-token authentication for the /v1 endpoints.

The Next.js server action is the only intended caller, so a single shared
secret is enough. When `AI_API_TOKEN` is empty (local development) auth is
disabled — that is intentional and documented in `.env.example`.
"""

from __future__ import annotations

import secrets
from typing import Annotated

from fastapi import Depends, Header

from .config import get_settings
from .errors import UnauthorizedError


def require_token(authorization: Annotated[str | None, Header()] = None) -> None:
    """Reject the request unless it carries the configured bearer token."""
    expected = get_settings().api_token
    if not expected:
        # Auth disabled (local dev). Never log the fact per-request.
        return

    scheme, _, presented = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not presented:
        raise UnauthorizedError()
    # Constant-time compare so response timing cannot leak the token.
    if not secrets.compare_digest(presented, expected):
        raise UnauthorizedError()


AuthDep = Depends(require_token)
