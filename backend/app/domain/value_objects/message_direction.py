"""Direction of a recorded message (06-ERD.md §3.11)."""

from enum import StrEnum


class MessageDirection(StrEnum):
    INBOUND = "inbound"  # from the customer
    OUTBOUND = "outbound"  # from the AI/system
