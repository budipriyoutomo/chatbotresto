"""Outlet entity — operational & conversation boundary (14 §1); carries opening hours & tz."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID


@dataclass
class Outlet:
    id: UUID
    tenant_id: UUID
    brand_id: UUID
    name: str
    slug: str
    address: str | None = None
    city: str | None = None
    latitude: Decimal | None = None
    longitude: Decimal | None = None
    phone: str | None = None
    opening_hours: dict[str, Any] = field(default_factory=dict)
    timezone: str = "Asia/Jakarta"
    status: str = "active"
    created_at: datetime | None = None
    updated_at: datetime | None = None
    deleted_at: datetime | None = None

    def is_active(self) -> bool:
        return self.status == "active" and self.deleted_at is None
