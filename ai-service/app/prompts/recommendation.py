"""Recommendation prompt — verbatim port of `src/ai/utils/prompt-builder.ts`.

The wording is load-bearing: it drives how the model chooses and formats a
pick, and the dual-run phase compares both providers. `tests/test_prompt_builder.py`
mirrors the four assertions in `src/ai/utils/prompt-builder.test.ts`.
"""

from __future__ import annotations

from typing import Iterable, Mapping

# Human-readable noun + guidance per media kind.
MEDIA_WORDING: dict[str, tuple[str, str, str]] = {
    "tv": (
        "TV show",
        "a television expert",
        "Use the show's first-air year as the year.",
    ),
    "animation": (
        "animated title (an animated film or animated/anime series)",
        "an animation and anime expert",
        "It must be animated. Use the release or first-air year as the year.",
    ),
    "movie": ("movie", "a movie expert", ""),
}


def media_wording(media_type: str | None) -> tuple[str, str, str]:
    """(noun, expert, extra) for a media kind; unknown values fall back to movie."""
    return MEDIA_WORDING.get(media_type or "movie", MEDIA_WORDING["movie"])


def build_tavily_context(results: Iterable[Mapping[str, object]]) -> str:
    rows = list(results)
    if not rows:
        return ""
    listing = "\n".join(
        f"{index + 1}. {row.get('title', '')} — {row.get('content', '')}" for index, row in enumerate(rows)
    )
    return f"Here are some real movies from recent search results:\n{listing}\n\n"


def build_exclude_list(movies: Iterable[str]) -> str:
    titles = list(movies)
    if not titles:
        return ""
    return f"\nDo NOT recommend any of these (already suggested): {', '.join(titles)}\n"


def build_recommendation_prompt(
    *,
    mood_or_genre: str,
    tavily_results: Iterable[Mapping[str, object]] = (),
    exclude_list: Iterable[str] = (),
    media_type: str | None = "movie",
) -> str:
    """Full prompt text. `{{{moodOrGenre}}}` from the Genkit template is
    substituted here because the Python service has no Handlebars layer."""
    results = list(tavily_results)
    tavily_context = build_tavily_context(results)
    has_context = len(results) > 0
    exclusion = build_exclude_list(exclude_list)
    noun, expert, extra = media_wording(media_type)

    if has_context:
        context_line = f"You may pick from the search results above or recommend any other great {noun} that fits."
    else:
        context_line = f"Recommend any excellent {noun} that fits the criteria."

    accuracy_line = (
        "Provide accurate information: real title, correct year, genre, a compelling 2-3 sentence "
        f"description, rating out of 10, and age rating.{f' {extra}' if extra else ''}"
    )

    return (
        f"You are {expert}. Recommend ONE excellent {noun} based on the user's mood or genre preference.\n"
        "\n"
        f"{tavily_context}{context_line}\n"
        "\n"
        f"{accuracy_line}\n"
        f"{exclusion}\n"
        f"Recommend a DIFFERENT {noun} each time. Be creative.\n"
        "\n"
        f"Mood or Genre: {mood_or_genre}\n"
    )
