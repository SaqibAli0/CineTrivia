"""TMDB client: search, poster URLs and recommendation verification.

Port of the parts of `src/lib/tmdb.ts` the AI flows use (`searchMovie`,
`getPosterUrl`, `getGenreLabel`, `verifyMovie`) plus the content filter.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from ..config import get_settings
from ..errors import UpstreamError
from ._http import HttpStatusError, get_json
from .cache import tmdb_search_cache
from .filter import is_pornographic

TMDB_BASE_URL = "https://api.themoviedb.org/3"
TMDB_IMAGE_BASE = "https://image.tmdb.org/t/p"
POSTER_SIZE_LARGE = "w500"  # matches POSTER_SIZES.large in TS

# TMDB genre ID mapping (same table as src/lib/tmdb.ts).
GENRE_MAP: dict[int, str] = {
    28: "Action",
    12: "Adventure",
    16: "Animation",
    35: "Comedy",
    80: "Crime",
    99: "Documentary",
    18: "Drama",
    10751: "Family",
    14: "Fantasy",
    36: "History",
    27: "Horror",
    10402: "Music",
    9648: "Mystery",
    10749: "Romance",
    878: "Sci-Fi",
    53: "Thriller",
    10752: "War",
    37: "Western",
}

_NON_ALNUM = re.compile(r"[^a-z0-9]+")


@dataclass(frozen=True)
class VerifiedMovie:
    """Normalized match returned by `verify_movie` (TS: VerifiedMovie)."""

    title: str
    year: int
    rating: float
    genre: str
    overview: str
    posterUrl: str


def normalize_title(value: str) -> str:
    """Lowercase, strip accents and punctuation (same as `verifyMovie`)."""
    decomposed = unicodedata.normalize("NFKD", (value or "").lower())
    without_marks = "".join(char for char in decomposed if not unicodedata.combining(char))
    return _NON_ALNUM.sub(" ", without_marks).strip()


def poster_url(poster_path: str | None) -> str:
    """Full poster URL from TMDB's poster_path ("" when absent)."""
    if not poster_path:
        return ""
    return f"{TMDB_IMAGE_BASE}/{POSTER_SIZE_LARGE}{poster_path}"


def genre_label(genre_ids: list[int] | None) -> str:
    """Map TMDB genre ids to a readable label, max two genres."""
    names = [GENRE_MAP[genre_id] for genre_id in (genre_ids or [])[:2] if genre_id in GENRE_MAP]
    return " / ".join(names) or "Drama"


def _headers() -> dict[str, str]:
    settings = get_settings()
    if not settings.tmdb_api_key:
        # Same contract as TS: a missing key is a hard error, surfaced as 503.
        raise UpstreamError()
    return {}


async def _request(endpoint: str, params: dict[str, str]) -> dict:
    headers = _headers()
    settings = get_settings()
    merged = {
        "api_key": settings.tmdb_api_key,
        "language": "en-US",
        "include_adult": "false",
        **params,
    }
    try:
        return await get_json(TMDB_BASE_URL, endpoint, source="TMDB", params=merged, headers=headers)
    except HttpStatusError as error:
        # Real HTTP error (bad key, 5xx). Do not leak the endpoint's URL.
        raise UpstreamError() from error


async def _search_results(query: str, year: int | None) -> list[dict]:
    """`/search/movie` results, cached for 1 hour per query+year."""
    cache_key = f"{normalize_title(query)}|{year or ''}"
    cached = tmdb_search_cache.get(cache_key)
    if cached is not None:
        return cached

    params: dict[str, str] = {"query": query}
    if year:
        params["year"] = str(year)
    data = await _request("/search/movie", params)
    results = data.get("results") or []
    tmdb_search_cache.set(cache_key, results)
    return results


async def search_movie(title: str, year: int | None = None) -> dict | None:
    """First TMDB result for a title (poster lookups; no filtering)."""
    try:
        results = await _search_results(title, year)
    except Exception:
        return None
    return results[0] if results else None


async def verify_movie(title: str, year: int | None = None) -> VerifiedMovie | None:
    """Verify an AI-suggested movie against TMDB.

    Tries title+year first, then title-only (the model often invents the year).
    Prefers an exact normalized title match with a poster, else the first
    filtered result that has a poster, else the first filtered result.
    Returns None for "no confident match"; raises `Unreachable` when TMDB is down.
    """
    target = normalize_title(title)

    candidates: list[dict] = []
    if year:
        candidates = await _search_results(title, year)
    if not candidates:
        candidates = await _search_results(title, None)
    if not candidates:
        return None

    safe = [
        movie
        for movie in candidates
        if not is_pornographic(
            movie.get("title") or "",
            movie.get("overview") or "",
            bool(movie.get("adult")),
        )
    ]
    if not safe:
        return None

    exact = next(
        (m for m in safe if normalize_title(m.get("title") or "") == target and m.get("poster_path")),
        None,
    )
    match = exact or next((m for m in safe if m.get("poster_path")), None) or safe[0]

    release_date = match.get("release_date") or ""
    match_year = int(release_date.split("-")[0]) if release_date[:4].isdigit() else (year or 0)
    vote = match.get("vote_average") or 0

    return VerifiedMovie(
        title=match.get("title") or title,
        year=match_year,
        rating=round(float(vote) * 10) / 10,
        genre=genre_label(match.get("genre_ids")),
        overview=match.get("overview") or "",
        posterUrl=poster_url(match.get("poster_path")),
    )
