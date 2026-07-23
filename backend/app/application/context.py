"""RequestContext — the authenticated caller's identity and scope (04 §3.2, 15 §3).

Built from the JWT plus BM/OM assignments resolved from the DB per request. Every use case
receives this and derives tenant/brand/outlet filters from it — never from client input.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from uuid import UUID

from app.domain.errors import DomainValidationError
from app.domain.value_objects.role import Role


@dataclass(frozen=True)
class RequestContext:
    user_id: UUID
    role: Role
    tenant_id: UUID | None
    brand_ids: frozenset[UUID] = field(default_factory=frozenset)
    outlet_ids: frozenset[UUID] = field(default_factory=frozenset)

    @property
    def is_super_admin(self) -> bool:
        return self.role is Role.SUPER_ADMIN

    def owns_tenant(self, tenant_id: UUID) -> bool:
        """True if the caller may act within the given tenant (SA: any; others: their own)."""
        return self.is_super_admin or self.tenant_id == tenant_id

    def require_tenant_id(self) -> UUID:
        """Return the caller's tenant_id, or raise if they have none (should never happen
        for non-super_admin roles, whose tenant_id is guaranteed by the User invariant)."""
        if self.tenant_id is None:
            raise DomainValidationError("caller has no tenant scope")
        return self.tenant_id
