"""Connection states of a WhatsApp instance (06-ERD.md §3.5)."""

from __future__ import annotations

from enum import StrEnum


class WhatsappStatus(StrEnum):
    DISCONNECTED = "disconnected"
    PAIRING = "pairing"
    CONNECTED = "connected"

    @classmethod
    def from_gateway(cls, raw: str) -> WhatsappStatus:
        """Map a WUZAPI-reported state onto our three states.

        The exact vocabulary WUZAPI returns is not yet verified (07 §9), so anything we do
        not recognise is treated as ``disconnected`` — the safe reading, since an unknown
        state must never be presented to an operator as a working connection.
        """
        try:
            return cls(raw.strip().lower())
        except ValueError:
            return cls.DISCONNECTED
