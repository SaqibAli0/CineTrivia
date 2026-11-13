"""Fun-fact prompt — port of the neutral prompt in `src/ai/flows/movie-fun-fact.ts`.

Neutral wording ("title") so the same prompt works for movies, TV shows and
animated titles without a separate prompt per media type.
"""

from __future__ import annotations

FUN_FACT_PROMPT = (
    "You are an entertainment trivia expert. Generate one interesting and relevant fun fact or "
    'behind-the-scenes trivia about the title "{movie_title}" (a movie, TV show, or animated '
    "production). Keep it concise — two to three sentences max."
)


def build_fun_fact_prompt(movie_title: str) -> str:
    return FUN_FACT_PROMPT.format(movie_title=movie_title)
