"""Content safety filter — direct port of `src/lib/content-filter.ts`.

Goal: keep the app family-friendly by removing *pornographic* titles (hardcore
adult films and porn parodies) that slip past TMDB's `include_adult=false`,
WITHOUT removing legitimate R-rated movies. When unsure, KEEP the title.

The patterns are copied verbatim from the TypeScript module; changing one
without the other breaks parity, so `tests/test_filter.py` pins the expected
verdicts for a shared list of titles.
"""

from __future__ import annotations

import re

# "XXX" as a standalone word (rating marker), etc.
HARDCORE_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"\bx{3}\b",
        r"\bhardcore\s+(porn|sex|xxx)\b",
        r"\bporn(o|ographic|ography)?\b",
        r"\bhentai\b",
        r"\bpornstar\b",
        r"\bmilf\b",
        r"\bgangbang\b",
        r"\bbukkake\b",
        r"\bcreampie\b",
        r"\bcumshot\b",
        r"\bdeep\s?throat\b",
        r"\bfootjob\b|\bhandjob\b|\bblowjob\b",
        r"\banal\s+(sex|scene|creampie)\b",
        r"\b(a\s+)?(xxx|porn|adult)\s+parody\b",
        r"\bparody\s+(xxx|porn)\b",
    )
)

# Softcore / erotica / adult-parody markers. Intentionally over-inclusive: the
# reputational risk of surfacing sexploitation parodies outweighs dropping the
# rare legitimate title that happens to contain one of these words.
SOFTCORE_PATTERNS: tuple[re.Pattern[str], ...] = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"\bbikini\b",
        r"\berotica?\b",
        r"\bsoftcore\b",
        r"\bsexploitation\b",
        r"\bplayboy\b",
        r"\bpenthouse\s+pet",
        r"\bnympho\w*\b",
        r"\bnude\s+(girls?|models?|women|coeds?)\b",
        r"\bsex\s+(romp|kitten)\b",
    )
)

# Porn-parody title shapes ("<X>: A XXX Parody", "... Porn Parody", "(XXX ...)").
PARODY_SUFFIX = re.compile(
    r"(:\s*(a\s+)?(xxx|porn|adult)\b[^:]*\bparody\b|\b(xxx|porn|adult)\s+parody\b|\(\s*(xxx|porn|adult)\b)",
    re.IGNORECASE,
)


def is_pornographic(title: str, overview: str | None = None, adult: bool = False) -> bool:
    """True when a title should be REMOVED (pornographic / porn parody)."""
    # 1) Trust TMDB's own adult flag.
    if adult:
        return True

    for text in (title or "", overview or ""):
        if not text:
            continue
        if PARODY_SUFFIX.search(text):
            return True
        if any(pattern.search(text) for pattern in HARDCORE_PATTERNS):
            return True
        if any(pattern.search(text) for pattern in SOFTCORE_PATTERNS):
            return True

    return False
