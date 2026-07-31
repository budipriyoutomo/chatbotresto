"""WhatsApp MSISDN normalisation — the lookup key of the Tenant Resolver (06-ERD.md §4)."""

import re

from app.domain.errors import DomainValidationError

_SEPARATORS = re.compile(r"[\s\-().]")
_DIGITS = re.compile(r"^[1-9][0-9]{8,14}$")


def normalize_phone_number(value: str) -> str:
    """Return the number as bare digits in international form (no ``+``, no separators).

    ``whatsapp_instances.phone_number`` is globally unique and is matched verbatim against the
    ``from`` field of inbound WUZAPI events, so every write must pass through here. Local
    formats (leading ``0``) are rejected rather than guessed: the country cannot be inferred
    from the number alone, and a wrong guess would point messages at the wrong outlet.
    """
    digits = _SEPARATORS.sub("", value).lstrip("+")
    if not _DIGITS.fullmatch(digits):
        raise DomainValidationError(
            f"Invalid WhatsApp number: {value!r} — expected 9–15 digits in international format"
        )
    return digits
