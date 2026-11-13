"""TVmaze client for TV / animation verification.

Port of `verifyShow` (+ `stripHtml`, `isAnimationShow`) from `src/lib/tvmaze.ts`.
TVmaze's public tier needs no API key; a premium key, when configured, is sent
via HTTP Basic auth exactly like the TypeScript client.
"""

from __future__ import annotations

import base64
import html
import re
from dataclasses import dataclass

from ..config import get_settings
from ._http import HttpStatusError, get_json
from .cache import tvmaze_search_cache
from .filter import is_pornographic

TVMAZE_BASE_URL = "https://api.tvmaze.com"
USER_AGENT = "CineTrivia/1.0 (+https://cinetrivia.netlify.app)"

# Genre tags that mark a show as animation (case-insensitive).
ANIMATION_TAGS = ("anime", "animation", "cartoon")

_TAG = re.compile(r"<[^>]*>")
_WHITESPACE = re.compile(r"\s+")


@dataclass(frozen=True)
class VerifiedShow:
    """Normalized match returned by `verify_show` (TS: VerifiedShow)."""

    title: str
    year: int
    rating: float
    genre: str
    overview: str
    posterUrl: str
    isAnimation: bool


def strip_html(value: str | None) -> str:
    """TVmaze summaries are short HTML fragments → plain text."""
    if not value:
        return ""
    text = _TAG.sub("", value)
    text = html.unescape(text)
    return _WHITESPACE.sub(" ", text).strip()


def is_animation_show(show: dict) -> bool:
    tags = [str(tag).lower() for tag in (show.get("genres") or [])]
    if any(tag in ANIMATION_TAGS for tag in tags):
        return True
    return str(show.get("type") or "").lower() == "animation"


def _headers() -> dict[str, str]:
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    key = get_settings().tvmaze_api_key
    if key:
        # Premium tier uses HTTP Basic auth (username = key, empty password).
        token = base64.b64encode(f"{key}:".encode()).decode()
        headers["Authorization"] = f"Basic {token}"
    return headers


def _year_from(date: str | None) -> int:
    if not date:
        return 0
    head = date[:4]
    return int(head) if head.isdigit() else 0


def _poster_from(image: dict | None) -> str:
    image = image or {}
    return image.get("original") or image.get("medium") or ""


def _genre_label(genres: list[str] | None) -> str:
    return " / ".join((genres or [])[:2]) or "Drama"


def _is_safe(show: dict) -> bool:
    """Content-safety gate — fails CLOSED, like `isSafeShow` in TS."""
    try:
        return not is_pornographic(show.get("name") or "", strip_html(show.get("summary")))
    except Exception:
        return False


async def _singlesearch(title: str) -> dict | None:
    """`/singlesearch/shows?q=` → one show, or None on 404/no match."""
    cache_key = title.strip().lower()
    cached = tvmaze_search_cache.get(cache_key)
    if cached is not None:
        return cached

    try:
        show = await get_json(
            TVMAZE_BASE_URL,
            "/singlesearch/shows",
            source="TVmaze",
            params={"q": title},
            headers=_headers(),
        )
    except HttpStatusError:
        # 404 means "no such show" — a genuine miss, not an outage.
        return None

    if not isinstance(show, dict) or not show.get("id"):
        return None
    tvmaze_search_cache.set(cache_key, show)
    return show


async def verify_show(
    title: str,
    year: int | None = None,
    require_animation: bool = False,
) -> VerifiedShow | None:
    """Verify an AI pick against TVmaze.

    Returns the real record (so the caller can correct a hallucinated year and
    attach the correct poster), None when there is no confident match, and
    re-raises `Unreachable` when TVmaze is down so the caller can tell the two
    apart. `year` is accepted for signature parity; TVmaze's top hit is already
    relevance-ranked, exactly as in the TypeScript implementation.
    """
    show = await _singlesearch(title)
    if show is None:
        return None
    if not _is_safe(show):
        return None

    animation = is_animation_show(show)
    if require_animation and not animation:
        return None

    average = (show.get("rating") or {}).get("average")
    return VerifiedShow(
        title=show.get("name") or title,
        year=_year_from(show.get("premiered")),
        rating=round(float(average) * 10) / 10 if average else 0,
        genre=_genre_label(show.get("genres")),
        overview=strip_html(show.get("summary")),
        posterUrl=_poster_from(show.get("image")),
        isAnimation=animation,
    )


__all__ = [
    "TVMAZE_BASE_URL",
    "VerifiedShow",
    "is_animation_show",
    "strip_html",
    "verify_show",
]
