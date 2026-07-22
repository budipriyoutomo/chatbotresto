"""In-memory login throttle (07 §3: 5 failures / 15 min per email+IP).

MVP single-instance implementation. Backend is otherwise stateless (AGENTS.md §10 #14);
this counter is the one deliberate exception and should move to Redis when scaling
horizontally (tracked for Sprint 4 hardening).
"""

from __future__ import annotations

import time

from app.domain.errors import RateLimitExceeded


class InMemoryLoginThrottle:
    def __init__(self, max_failures: int, window_seconds: int) -> None:
        self._max = max_failures
        self._window = window_seconds
        self._hits: dict[str, list[float]] = {}

    def _recent(self, key: str, now: float) -> list[float]:
        cutoff = now - self._window
        hits = [t for t in self._hits.get(key, []) if t >= cutoff]
        self._hits[key] = hits
        return hits

    def check(self, key: str) -> None:
        if len(self._recent(key, time.monotonic())) >= self._max:
            raise RateLimitExceeded("too many failed login attempts, try again later")

    def record_failure(self, key: str) -> None:
        now = time.monotonic()
        self._recent(key, now).append(now)

    def reset(self, key: str) -> None:
        self._hits.pop(key, None)
