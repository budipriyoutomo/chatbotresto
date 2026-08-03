"""Conversation entity — one thread per (outlet, customer_phone) (06-ERD.md §3.10).

Retention (PRD §12, decided 31 Jul 2026): threads are **anonymised**, not deleted, once they
have been idle for the retention period. The row survives so volume and latency history stays
intact; what identifies the customer does not.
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
    anonymized_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    def touch(self, when: datetime, customer_name: str | None = None) -> None:
        """Advance the thread on a new message; fill the customer name if newly known."""
        self.last_message_at = when
        self.updated_at = when
        if customer_name and not self.customer_name:
            self.customer_name = customer_name

    def anonymize(self, when: datetime) -> None:
        """Strip what identifies the customer, keep what makes the row countable.

        ``customer_phone`` is NOT NULL and half of a UNIQUE key, so it becomes a pseudonym
        derived from the thread id rather than being blanked — that keeps the constraint
        satisfiable and stays stable if the job ever runs twice.
        """
        self.customer_phone = f"anon:{self.id}"
        self.customer_name = None
        self.anonymized_at = when
        self.updated_at = when

    @property
    def is_anonymized(self) -> bool:
        return self.anonymized_at is not None
