"""Menu item entity (06-ERD.md §3.6).

``outlet_id IS NULL`` = brand default, valid for every outlet of the brand; a row carrying an
``outlet_id`` is that outlet's local item — and overrides the brand default of the same name
(14-Multi-Tenant-Design.md §5, resolved by ``domain.services.catalog_resolution``).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from app.domain.value_objects.money import Money


@dataclass
class MenuItem:
    id: UUID
    tenant_id: UUID
    brand_id: UUID
    outlet_id: UUID | None
    name: str
    price: Money
    category: str | None = None
    description: str | None = None
    is_available: bool = True
    image_url: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    deleted_at: datetime | None = None

    @property
    def is_outlet_local(self) -> bool:
        return self.outlet_id is not None
