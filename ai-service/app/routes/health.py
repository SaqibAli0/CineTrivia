"""Health check.

Reports configuration *status* only — never key values, never upstream URLs.
`status` stays "ok" when the process is up; a caller that needs to know whether
an upstream is configured reads the `upstreams` booleans.
"""

from __future__ import annotations

from fastapi import APIRouter

from ..config import FALLBACK_MODEL, PRIMARY_MODEL, get_settings

router = APIRouter(tags=["health"])


@router.get("/healthz")
def healthz() -> dict[str, object]:
    settings = get_settings()
    return {
        "status": "ok",
        "provider": "gemini",
        "models": [PRIMARY_MODEL, FALLBACK_MODEL],
        "upstreams": settings.upstream_status,
    }
