"""Tavily search: recommendation context and the poster fallback.

Port of `src/ai/services/tavily.ts`. Always best-effort: a Tavily failure must
never fail a recommendation request (the prompt just runs without context).
"""

from __future__ import annotations

import logging

import httpx

from ..config import get_settings
from ..errors import UpstreamError

logger = logging.getLogger("app.tavily")

TAVILY_API_URL = "https://api.tavily.com/search"


class TavilyError(Exception):
    """Tavily returned an unusable response (missing poster, bad status)."""


async def _search(
    *,
    query: str,
    max_results: int = 5,
    include_images: bool = False,
    search_depth: str = "basic",
) -> dict:
    settings = get_settings()
    if not settings.tavily_api_key:
        raise UpstreamError()

    payload = {
        "api_key": settings.tavily_api_key,
        "query": query,
        "search_depth": search_depth,
        "include_images": include_images,
        "include_image_descriptions": include_images,
        "max_results": max_results,
    }

    try:
        async with httpx.AsyncClient(timeout=settings.upstream_timeout_seconds) as client:
            response = await client.post(TAVILY_API_URL, json=payload)
    except Exception as error:
        # Class name only: the URL is constant but the payload holds the key.
        logger.warning("Tavily search unreachable (%s)", type(error).__name__)
        raise TavilyError("Tavily unreachable") from error

    if not response.is_success:
        logger.warning("Tavily search failed (%s)", response.status_code)
        raise TavilyError(f"Tavily search failed ({response.status_code})")

    return response.json() or {}


async def search_movies_by_genre(mood_or_genre: str) -> list[dict]:
    """Real-world movie context for the recommendation prompt."""
    data = await _search(query=f"best {mood_or_genre} movies highly rated recommendations")
    return data.get("results") or []


async def search_movie_poster(movie_title: str) -> str:
    """Poster image URL from Tavily; raises TavilyError when none is found."""
    data = await _search(
        query=f"{movie_title} movie poster official",
        include_images=True,
    )
    url = _extract_poster_url(data)
    if not url:
        raise TavilyError("No poster found in Tavily results")
    return url


def _extract_poster_url(data: dict) -> str:
    images = data.get("images") or []
    for image in images:
        if isinstance(image, str):
            url, description = image, ""
        else:
            url = image.get("url") or ""
            description = image.get("description") or ""
        haystack = f"{url} {description}".lower()
        if "poster" in haystack and "behind the scenes" not in haystack:
            return url

    if images:
        first = images[0]
        url = first if isinstance(first, str) else (first.get("url") or "")
        if url:
            return url

    for result in data.get("results") or []:
        if result.get("img_url"):
            return result["img_url"]

    return ""
