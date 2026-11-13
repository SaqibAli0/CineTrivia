"""POST /v1/fun-fact — port of `src/ai/flows/movie-fun-fact.ts`.

Fun facts are cached permanently per media-type+title (a movie's trivia never
changes); `skipCache` forces a fresh one, which then replaces the cached entry.
"""

from __future__ import annotations

from fastapi import APIRouter

from ..integrations.cache import fun_fact_cache
from ..integrations.gemini import generate_json
from ..prompts.fun_fact import build_fun_fact_prompt
from ..schemas import FunFactRequest, FunFactResponse

router = APIRouter(prefix="/fun-fact", tags=["ai"])


@router.post("", response_model=FunFactResponse)
async def fun_fact(request: FunFactRequest) -> FunFactResponse:
    cache_key = f"{request.mediaType or 'movie'}|{request.movieTitle.strip().lower()}"

    if not request.skipCache:
        cached = fun_fact_cache.get(cache_key)
        if cached:
            return FunFactResponse(funFact=cached)

    result = await generate_json(
        prompt=build_fun_fact_prompt(request.movieTitle),
        schema=FunFactResponse,
    )
    fun_fact_cache.set(cache_key, result.funFact)
    return result
