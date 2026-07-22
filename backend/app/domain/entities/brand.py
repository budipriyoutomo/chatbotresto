"""Brand entity — identity & catalog boundary within a tenant (14 §1)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID


@dataclass
class Brand:
    id: UUID
    tenant_id: UUID
    name: str
    slug: str
    description: str | None = None
    logo_url: str | None = None
    status: str = "active"
    created_at: datetime | None = None
    updated_at: datetime | None = None
    deleted_at: datetime | None = None

    def is_active(self) -> bool:
        return self.status == "active" and self.deleted_at is None
