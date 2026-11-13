"""In-memory caching helpers (mirrors src/lib/cache.ts).

The Python service is a separate deployment, so it keeps its own caches:
- TMDB/TVmaze search responses: 1 hour (mirrors `revalidate: 3600` in TS)
- fun facts: permanent (a movie's trivia never changes)
- poster URLs: permanent
"""

from __future__ import annotations

import threading
from typing import Generic, TypeVar

from cachetools import LRUCache, TTLCache

T = TypeVar("T")

ONE_HOUR_SECONDS = 60 * 60


class TtlCache(Generic[T]):
    """Thread-safe TTL cache with a hard size cap and oldest-first eviction."""

    def __init__(self, maxsize: int, ttl_seconds: float = ONE_HOUR_SECONDS) -> None:
        self._store: TTLCache[str, T] = TTLCache(maxsize=maxsize, ttl=ttl_seconds)
        self._lock = threading.Lock()

    def get(self, key: str) -> T | None:
        with self._lock:
            return self._store.get(key)

    def set(self, key: str, value: T) -> None:
        with self._lock:
            self._store[key] = value


class PermanentCache(Generic[T]):
    """Thread-safe LRU cache with no expiry (fun facts, poster URLs)."""

    def __init__(self, maxsize: int) -> None:
        self._store: LRUCache[str, T] = LRUCache(maxsize=maxsize)
        self._lock = threading.Lock()

    def get(self, key: str) -> T | None:
        with self._lock:
            return self._store.get(key)

    def set(self, key: str, value: T) -> None:
        with self._lock:
            self._store[key] = value


# Search responses: cheap to re-fetch, expensive to repeat within a request.
tmdb_search_cache: TtlCache[list[dict]] = TtlCache(maxsize=500)
tvmaze_search_cache: TtlCache[dict] = TtlCache(maxsize=500)

# Permanent entries.
fun_fact_cache: PermanentCache[str] = PermanentCache(maxsize=200)
poster_url_cache: PermanentCache[str] = PermanentCache(maxsize=300)
