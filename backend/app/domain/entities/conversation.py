"""Conversation entity — one thread per (outlet, customer_phone) (06-ERD.md §3.10).

Customer data: not soft-deleted; subject to the retention policy still open in 02-PRD.md §12.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass
class Conversation:
    id: UUID
    tenant_id: UUID
    outlet_id: UUID
    customer_phone: str
    customer_name: str | None = None
    detected_language: str | None = None
    status: str = "active"
    last_message_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    def touch(self, when: datetime, customer_name: str | None = None) -> None:
        """Advance the thread on a new message; fill the customer name if newly known."""
        self.last_message_at = when
        self.updated_at = when
        if customer_name and not self.customer_name:
            self.customer_name = customer_name
