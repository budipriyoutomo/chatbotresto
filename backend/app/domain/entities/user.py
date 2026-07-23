"""User entity — internal operator with exactly one RBAC role (15-RBAC.md §1)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from app.domain.errors import DomainValidationError
from app.domain.value_objects.role import Role


@dataclass
class User:
    id: UUID
    tenant_id: UUID | None
    email: str
    password_hash: str
    full_name: str
    role: Role
    is_active: bool = True
    last_login_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    deleted_at: datetime | None = None

    def __post_init__(self) -> None:
        # 15 §1: super_admin is the only role without a tenant; all others require one.
        if self.role.requires_tenant and self.tenant_id is None:
            raise DomainValidationError(f"{self.role.value} must belong to a tenant")
        if not self.role.requires_tenant and self.tenant_id is not None:
            raise DomainValidationError("super_admin must not belong to a tenant")
