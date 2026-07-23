"""The four fixed RBAC roles (15-RBAC.md §1) and their coarse capabilities."""

from enum import StrEnum


class Role(StrEnum):
    SUPER_ADMIN = "super_admin"
    TENANT_ADMIN = "tenant_admin"
    BRAND_MANAGER = "brand_manager"
    OUTLET_MANAGER = "outlet_manager"

    @property
    def requires_tenant(self) -> bool:
        """Only super_admin is cross-tenant and therefore has no tenant_id (15 §1)."""
        return self is not Role.SUPER_ADMIN

    def can_manage_tenants(self) -> bool:
        """Create/update/delete tenants is super_admin only (07 §4, 15 §2)."""
        return self is Role.SUPER_ADMIN

    def can_manage_organization(self) -> bool:
        """Create/update/delete brands, outlets, and users: SA or TA (15 §2)."""
        return self in (Role.SUPER_ADMIN, Role.TENANT_ADMIN)
