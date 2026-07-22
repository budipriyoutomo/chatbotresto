"""URL-safe slug validation shared by tenants, brands, and outlets."""

import re

from app.domain.errors import DomainValidationError

_SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_MAX_LENGTH = 100


def validate_slug(value: str) -> str:
    """Return the slug unchanged if it is lowercase alphanumeric with single hyphens.

    Rejects uppercase, spaces, leading/trailing/double hyphens, empty, and > 100 chars.
    """
    if len(value) > _MAX_LENGTH or not _SLUG_RE.fullmatch(value):
        raise DomainValidationError(f"Invalid slug: {value!r}")
    return value
