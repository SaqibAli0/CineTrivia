"""POST /v1/poster — port of `src/ai/flows/generate-movie-poster.ts`.

Strategy (cheapest first): cache → TMDB search → Tavily image search → "".
An empty string is returned (never cached) when no poster exists, and the UI
falls back to its placeholder.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter

from ..integrations import tavily
from ..integrations.cache import poster_url_cache
from ..integrations.tmdb import poster_url, search_movie
from ..schemas import PosterRequest, PosterResponse

logger = logging.getLogger("app.poster")

router = APIRouter(prefix="/poster", tags=["ai"])


@router.post("", response_model=PosterResponse)
async def poster(request: PosterRequest) -> PosterResponse:
    cache_key = request.title.strip().lower()

    cached = poster_url_cache.get(cache_key)
    if cached:
        return PosterResponse(posterDataUri=cached)

    # 1) TMDB (free).
    try:
        match = await search_movie(request.title)
        if match and match.get("poster_path"):
            url = poster_url(match.get("poster_path"))
            poster_url_cache.set(cache_key, url)
            return PosterResponse(posterDataUri=url)
    except Exception as error:
        logger.warning("TMDB poster lookup failed (%s)", type(error).__name__)

    # 2) Tavily (paid — last resort).
    try:
        url = await tavily.search_movie_poster(request.title)
        poster_url_cache.set(cache_key, url)
        return PosterResponse(posterDataUri=url)
    except Exception as error:
        logger.warning("Tavily poster lookup failed (%s)", type(error).__name__)

    # 3) Nothing found — the UI shows its placeholder.
    return PosterResponse(posterDataUri="")
