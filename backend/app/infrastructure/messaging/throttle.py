"""In-memory fixed-window throttle (07 §8).

One implementation serves both caps that share this shape — replies per customer number
(E6-S6) and webhook events per instance (Sprint 4) — since only the key and the limits differ.
The login throttle stays separate: it counts *failures* and locks out, which is a different
rule (``infrastructure/security/login_throttle.py``).

Single-process caveat: the counter lives in this process's memory, so with more than one app
container each gets its own budget. Moving it to Redis is what makes the backend genuinely
stateless (AGENTS §10 #14).
"""

from __future__ import annotations

import time
from collections.abc import Callable


class InMemoryFixedWindowThrottle:
    def __init__(
        self,
        max_hits: int,
        window_seconds: int,
        *,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self._max = max_hits
        self._window = window_seconds
        # Injectable so window expiry can be tested without depending on wall-clock resolution.
        self._monotonic = monotonic
        self._hits: dict[str, list[float]] = {}

    def allow(self, key: str, /) -> bool:
        """Register an attempt and return False when this key's window is exhausted."""
        now = self._monotonic()
        cutoff = now - self._window
        hits = [t for t in self._hits.get(key, []) if t >= cutoff]
        if len(hits) >= self._max:
            # A rejected attempt is deliberately not recorded: counting it would let a flood
            # hold the key locked indefinitely instead of for one window.
            self._hits[key] = hits
            return False
        hits.append(now)
        self._hits[key] = hits
        return True
