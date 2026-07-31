"""Promotion entity (06-ERD.md §3.8). ``outlet_id IS NULL`` = brand default (14 §5)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass
class Promotion:
    id: UUID
    tenant_id: UUID
    brand_id: UUID
    outlet_id: UUID | None
    title: str
    description: str
    starts_at: datetime
    ends_at: datetime | None = None
    is_active: bool = True
    terms: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    deleted_at: datetime | None = None

    def is_running_at(self, moment: datetime) -> bool:
        """Whether the promo may be shown at ``moment``.

        Both bounds are stored as TIMESTAMPTZ, i.e. absolute instants: comparing against an
        aware ``moment`` is correct regardless of the outlet timezone, which only governs how
        an operator's local input was converted on write.
        """
        if not self.is_active or self.deleted_at is not None:
            return False
        if moment < self.starts_at:
            return False
        return self.ends_at is None or moment <= self.ends_at

    @property
    def is_outlet_local(self) -> bool:
        return self.outlet_id is not None
