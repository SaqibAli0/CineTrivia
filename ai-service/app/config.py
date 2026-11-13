"""Environment and model configuration.

Secrets are read from the environment once and never logged or returned by an
endpoint. Environment loading order:

1. `ai-service/.env`   (service-specific overrides)
2. repository-root `.env` (so a normal local checkout needs no extra setup)

Real process environment variables always win over both files.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

SERVICE_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = SERVICE_DIR.parent

# Model ids must match `MODELS` in src/ai/config.ts so both providers answer
# with the same models during the dual-run phase.
PRIMARY_MODEL = "gemini-2.5-flash"
FALLBACK_MODEL = "gemini-2.5-flash-lite"

DEFAULT_CORS_ORIGINS = (
    "http://localhost:9002",
    "https://cinetrivia.netlify.app",
)

_env_loaded = False


def _load_env() -> None:
    """Load `.env` files once, without overriding real environment variables."""
    global _env_loaded
    if _env_loaded:
        return
    load_dotenv(SERVICE_DIR / ".env", override=False)
    load_dotenv(REPO_ROOT / ".env", override=False)
    _env_loaded = True


def _float_env(name: str, default: float) -> float:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _origins_env(name: str, default: tuple[str, ...]) -> tuple[str, ...]:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    origins = tuple(part.strip() for part in raw.split(",") if part.strip())
    return origins or default


@dataclass(frozen=True)
class Settings:
    """Resolved configuration. Contains secrets — never serialize this."""

    gemini_api_key: str
    tavily_api_key: str
    tmdb_api_key: str
    tvmaze_api_key: str
    api_token: str
    cors_origins: tuple[str, ...]
    request_timeout_seconds: float
    upstream_timeout_seconds: float

    @property
    def upstream_status(self) -> dict[str, bool]:
        """Which upstreams are configured. Booleans only — never key values."""
        return {
            # TVmaze's public tier needs no key, so it is always usable.
            "tmdb": bool(self.tmdb_api_key),
            "tvmaze": True,
            "tavily": bool(self.tavily_api_key),
        }


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    _load_env()
    return Settings(
        gemini_api_key=os.environ.get("GEMINI_API_KEY", "").strip(),
        tavily_api_key=os.environ.get("TAVILY_API_KEY", "").strip(),
        tmdb_api_key=os.environ.get("TMDB_API_KEY", "").strip(),
        tvmaze_api_key=os.environ.get("TVMAZE_API_KEY", "").strip(),
        api_token=os.environ.get("AI_API_TOKEN", "").strip(),
        cors_origins=_origins_env("AI_CORS_ORIGINS", DEFAULT_CORS_ORIGINS),
        request_timeout_seconds=_float_env("AI_REQUEST_TIMEOUT_SECONDS", 25.0),
        upstream_timeout_seconds=_float_env("AI_UPSTREAM_TIMEOUT_SECONDS", 10.0),
    )
