"""The four fixed RBAC roles (15-RBAC.md §1) and their coarse capabilities.

These predicates answer only the **permission** half of 15 §3 — "may this role do this kind of
thing at all", which fails with 403. The **scope** half — "is this particular row inside the
caller's tenant/brand/outlet" — belongs to the use cases and fails with 404, because a 403
would already confirm the row exists (07 §1).

Two predicates are deliberately kept apart even where they currently return the same answer:
``can_manage_organization`` and ``can_manage_users``. User administration is how privilege
itself is granted, so widening one must never silently widen the other.
"""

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
        """Create/update/delete brands and outlets: SA or TA (15 §2)."""
        return self in (Role.SUPER_ADMIN, Role.TENANT_ADMIN)

    def can_manage_users(self) -> bool:
        """Create/update/delete users and their assignments: SA or TA only (15 §2)."""
        return self in (Role.SUPER_ADMIN, Role.TENANT_ADMIN)

    def can_read_brands(self) -> bool:
        """Read brands: everyone except outlet_manager, who works below brand level (15 §2)."""
        return self is not Role.OUTLET_MANAGER

    def can_manage_brand_catalog(self) -> bool:
        """Write catalog rows that belong to a brand (``outlet_id IS NULL``) — SA/TA/BM (15 §2).

        Brand-level rows are the shared definition every outlet inherits, so an outlet manager
        may read them but never edit them; local deviation is expressed as an outlet row.
        """
        return self in (Role.SUPER_ADMIN, Role.TENANT_ADMIN, Role.BRAND_MANAGER)

    def can_manage_outlet_catalog(self) -> bool:
        """Write catalog rows that belong to an outlet — every role, within its scope (15 §2)."""
        return True

    def can_manage_whatsapp(self) -> bool:
        """Register/pair/delete WhatsApp instances: SA/TA only.

        Moving a number rewrites the phone→tenant mapping, the most sensitive row in the
        system (14 §4, AGENTS §7 #3).
        """
        return self in (Role.SUPER_ADMIN, Role.TENANT_ADMIN)
