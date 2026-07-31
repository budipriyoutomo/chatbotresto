"""FAQ entity (06-ERD.md §3.7). ``outlet_id IS NULL`` = brand default (14 §5)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass
class Faq:
    id: UUID
    tenant_id: UUID
    brand_id: UUID
    outlet_id: UUID | None
    question: str
    answer: str
    is_active: bool = True
    sort_order: int = 0
    created_at: datetime | None = None
    updated_at: datetime | None = None
    deleted_at: datetime | None = None

    @property
    def is_outlet_local(self) -> bool:
        return self.outlet_id is not None
