"""IANA timezone validation for outlets (used to evaluate opening hours & active promos)."""

from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.domain.errors import DomainValidationError


def validate_timezone(value: str) -> str:
    """Return the timezone name if it is a known IANA zone, else raise."""
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise DomainValidationError(f"Unknown timezone: {value!r}") from exc
    return value
