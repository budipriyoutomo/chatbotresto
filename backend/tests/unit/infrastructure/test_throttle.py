"""E6-S6 + Sprint 4: fixed-window throttle in-memory (07 §8).

Satu implementasi dipakai dua port — balasan per pelanggan (`ReplyThrottle`) dan webhook per
instance (`WebhookThrottle`) — karena aturannya identik, hanya kuncinya yang berbeda.
"""

from app.infrastructure.messaging.throttle import InMemoryFixedWindowThrottle


class TestInMemoryFixedWindowThrottle:
    def test_allows_up_to_the_cap_then_blocks(self) -> None:
        throttle = InMemoryFixedWindowThrottle(max_hits=2, window_seconds=60)
        assert throttle.allow("628111") is True
        assert throttle.allow("628111") is True
        assert throttle.allow("628111") is False

    def test_budget_is_per_key(self) -> None:
        throttle = InMemoryFixedWindowThrottle(max_hits=1, window_seconds=60)
        assert throttle.allow("628111") is True
        assert throttle.allow("628111") is False
        # A different key still has its own budget.
        assert throttle.allow("628222") is True

    def test_window_expiry_frees_the_budget(self) -> None:
        clock = [1000.0]
        throttle = InMemoryFixedWindowThrottle(
            max_hits=1, window_seconds=60, monotonic=lambda: clock[0]
        )
        assert throttle.allow("628111") is True
        assert throttle.allow("628111") is False

        clock[0] += 61  # the window has rolled over
        assert throttle.allow("628111") is True

    def test_a_blocked_attempt_does_not_extend_the_window(self) -> None:
        """Rejections must not count as hits, or a flood would keep the key locked forever."""
        clock = [1000.0]
        throttle = InMemoryFixedWindowThrottle(
            max_hits=1, window_seconds=60, monotonic=lambda: clock[0]
        )
        assert throttle.allow("k") is True

        for _ in range(5):  # a flood mid-window
            clock[0] += 5
            assert throttle.allow("k") is False

        clock[0] += 61 - 25  # 60s after the one accepted hit
        assert throttle.allow("k") is True
