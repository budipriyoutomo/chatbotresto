"""Outlet opening hours value object (06-ERD.md §3.3: outlets.opening_hours JSONB)."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.domain.errors import DomainValidationError

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
_TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


@dataclass(frozen=True)
class TimeRange:
    open: str
    close: str

    def __post_init__(self) -> None:
        for value in (self.open, self.close):
            if not _TIME_RE.fullmatch(value):
                raise DomainValidationError(f"Invalid time (expected HH:MM): {value!r}")
        if self.open >= self.close:
            raise DomainValidationError(
                f"Opening time must be before closing: {self.open}-{self.close}"
            )


@dataclass(frozen=True)
class OpeningHours:
    hours: dict[str, list[TimeRange]]

    @classmethod
    def from_dict(cls, raw: dict[str, object]) -> OpeningHours:
        """Validate and normalize a per-day opening-hours mapping.

        Shape: ``{"mon": [{"open": "09:00", "close": "22:00"}], ...}``. Empty is allowed
        (opening hours unknown). Raises DomainValidationError on any malformed entry.
        """
        hours: dict[str, list[TimeRange]] = {}
        for day, ranges in raw.items():
            if day not in DAYS:
                raise DomainValidationError(f"Unknown day key: {day!r}")
            if not isinstance(ranges, list):
                raise DomainValidationError(f"Opening hours for {day!r} must be a list")
            parsed: list[TimeRange] = []
            for item in ranges:
                if not isinstance(item, dict) or "open" not in item or "close" not in item:
                    raise DomainValidationError(f"Each range needs 'open' and 'close': {item!r}")
                parsed.append(TimeRange(open=str(item["open"]), close=str(item["close"])))
            hours[day] = parsed
        return cls(hours=hours)

    def to_dict(self) -> dict[str, list[dict[str, str]]]:
        return {
            day: [{"open": r.open, "close": r.close} for r in ranges]
            for day, ranges in self.hours.items()
        }
