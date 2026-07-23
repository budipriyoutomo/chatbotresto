"""Tenant entity — root of the multi-tenant hierarchy (14-Multi-Tenant-Design.md §1)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID


@dataclass
class Tenant:
    id: UUID
    name: str
    slug: str
    status: str = "active"
    settings: dict[str, Any] = field(default_factory=dict)
    created_at: datetime | None = None
    updated_at: datetime | None = None
    deleted_at: datetime | None = None

    def is_active(self) -> bool:
        return self.status == "active" and self.deleted_at is None
