"""Pydantic mirrors of the TypeScript contract in `src/ai/types.ts`.

Field names are intentionally camelCase (not Pythonic) so the JSON on the wire
is byte-for-byte compatible with the Genkit flows the Next.js app used before
the migration. `tests/test_contract.py` asserts these keys against the
recorded Genkit outputs.

`RecommendResponse` doubles as the Gemini `response_schema`, so it must stay a
plain flat object of primitives — no optionals except `posterUrl`.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

MediaKind = Literal["movie", "tv", "animation"]

# Mirrors MAX_INPUT_LENGTH in src/app/actions.ts.
MAX_INPUT_LENGTH = 200


class RecommendRequest(BaseModel):
    """POST /v1/recommendation body (TS: RecommendMovieInput)."""

    moodOrGenre: str = Field(min_length=1, max_length=MAX_INPUT_LENGTH)
    mediaType: MediaKind | None = None
    # Owned by the Next.js app (recent picks). Never stored server-side.
    excludeList: list[str] | None = None


class RecommendResponse(BaseModel):
    """Recommendation payload (TS: RecommendMovieOutput)."""

    title: str
    year: int
    genre: str
    description: str
    rating: float
    ageRating: str
    posterUrl: str | None = None


class FunFactRequest(BaseModel):
    """POST /v1/fun-fact body (TS: MovieFunFactInput)."""

    movieTitle: str = Field(min_length=1, max_length=MAX_INPUT_LENGTH)
    skipCache: bool | None = None
    mediaType: MediaKind | None = None


class FunFactResponse(BaseModel):
    """TS: MovieFunFactOutput."""

    funFact: str


class PosterRequest(BaseModel):
    """POST /v1/poster body (TS: GenerateMoviePosterInput)."""

    title: str = Field(min_length=1, max_length=MAX_INPUT_LENGTH)
    description: str = ""
    genre: str = ""


class PosterResponse(BaseModel):
    """TS: GenerateMoviePosterOutput.

    The field name is historical: `posterDataUri` now holds a plain URL ("" when
    no poster was found), which is what the UI already expects.
    """

    posterDataUri: str
