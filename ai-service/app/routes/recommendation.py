"""POST /v1/recommendation — port of `src/ai/flows/movie-recommendation.ts`.

The flow is intentionally identical to the TypeScript one:

1. fetch Tavily context (best-effort; a failure just means no context),
2. generate a candidate with Gemini (primary → fallback),
3. verify it against the RIGHT source — movies → TMDB, tv → TVmaze,
   animation → TVmaze (animation-gated) then TMDB,
4. verified → overwrite title/year/rating/genre/description/poster with the
   real record; unreachable upstream → keep the AI pick untouched;
   verified-as-not-real → add to the exclude list and retry once, then accept.

There is NO response cache: repeat clicks must yield a different pick. The
exclude list is owned by the caller (the Next.js app) and never stored here.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter

from ..errors import Unreachable, UpstreamError
from ..integrations import tavily
from ..integrations.gemini import generate_json
from ..integrations.tmdb import VerifiedMovie, verify_movie
from ..integrations.tvmaze import VerifiedShow, verify_show
from ..prompts.recommendation import build_recommendation_prompt
from ..schemas import RecommendRequest, RecommendResponse

logger = logging.getLogger("app.recommendation")

router = APIRouter(prefix="/recommendation", tags=["ai"])

MAX_ATTEMPTS = 2


# `exclude_none` is load-bearing, not cosmetic: the TS flow writes
# `posterUrl: verified.posterUrl || undefined`, so the key is ABSENT when no
# poster could be resolved. Serializing `null` instead breaks the zod contract
# in src/ai/types.ts (`z.string().optional()` rejects null) and the browser
# would receive a shape it never had to handle before.
@router.post("", response_model=RecommendResponse, response_model_exclude_none=True)
async def recommend(request: RecommendRequest) -> RecommendResponse:
    media_type = request.mediaType or "movie"
    context = await _fetch_context(request.moodOrGenre)

    # Caller-owned list; only extended locally for the retry, never persisted.
    exclude_list = list(request.excludeList or [])

    for attempt in range(MAX_ATTEMPTS):
        prompt = build_recommendation_prompt(
            mood_or_genre=request.moodOrGenre,
            tavily_results=context,
            exclude_list=exclude_list,
            media_type=media_type,
        )
        candidate = await generate_json(prompt=prompt, schema=RecommendResponse)

        verified, verification_skipped = await _verify(candidate, media_type)

        if verified is not None:
            return _merge(candidate, verified)
        if verification_skipped:
            # Network down — trust the AI's original pick rather than "fixing"
            # a good recommendation into a worse fallback.
            return candidate

        # Verified as NOT real (likely a hallucination): remember it and retry.
        exclude_list.append(f"{candidate.title.lower()} ({candidate.year})")
        if attempt == MAX_ATTEMPTS - 1:
            return candidate

    raise UpstreamError()


async def _fetch_context(mood_or_genre: str) -> list[dict]:
    try:
        return await tavily.search_movies_by_genre(mood_or_genre)
    except Exception as error:
        logger.warning("Tavily context unavailable (%s), continuing", type(error).__name__)
        return []


async def _verify(
    candidate: RecommendResponse, media_type: str
) -> tuple[VerifiedMovie | VerifiedShow | None, bool]:
    """Return (verified record | None, skipped_because_unreachable)."""
    try:
        if media_type == "tv":
            return await verify_show(candidate.title, candidate.year), False

        if media_type == "animation":
            # An animated pick may be a SERIES (TVmaze) or a FILM (TMDB).
            as_series = await verify_show(candidate.title, candidate.year, require_animation=True)
            if as_series is not None:
                return as_series, False
            return await verify_movie(candidate.title, candidate.year), False

        return await verify_movie(candidate.title, candidate.year), False
    except Unreachable as error:
        logger.warning("%s unreachable, keeping the AI pick", error.source)
        return None, True


def _merge(candidate: RecommendResponse, verified: VerifiedMovie | VerifiedShow) -> RecommendResponse:
    """Overwrite AI claims with verified data (mirrors the TS `output` literal)."""
    return candidate.model_copy(
        update={
            "title": verified.title,
            "year": verified.year,
            "rating": verified.rating if verified.rating > 0 else candidate.rating,
            "genre": candidate.genre or verified.genre,
            "description": candidate.description or verified.overview,
            "posterUrl": verified.posterUrl or None,
        }
    )
