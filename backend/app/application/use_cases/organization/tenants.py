"""Tenant CRUD use cases (E2-S1). SA manages all; TA reads/limited-updates its own (15 §2)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID, uuid4

from app.application.context import RequestContext
from app.application.ports.clock import Clock
from app.application.ports.repositories import TenantRepository
from app.domain.entities.tenant import Tenant
from app.domain.errors import (
    DomainValidationError,
    EntityNotFound,
    PermissionDenied,
    ResourceConflict,
    ScopeViolation,
)
from app.domain.value_objects.role import Role
from app.domain.value_objects.slug import validate_slug

TENANT_STATUSES = frozenset({"active", "suspended"})


@dataclass(frozen=True)
class NewTenant:
    name: str
    slug: str
    settings: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class TenantChanges:
    name: str | None = None
    status: str | None = None
    settings: dict[str, Any] | None = None


class CreateTenant:
    def __init__(self, tenants: TenantRepository, clock: Clock) -> None:
        self._tenants = tenants
        self._clock = clock

    async def execute(self, ctx: RequestContext, data: NewTenant) -> Tenant:
        if not ctx.role.can_manage_tenants():
            raise PermissionDenied("only super_admin can create tenants")
        validate_slug(data.slug)
        if await self._tenants.get_by_slug(data.slug) is not None:
            raise ResourceConflict(f"tenant slug already exists: {data.slug}")
        now = self._clock.now()
        tenant = Tenant(
            id=uuid4(),
            name=data.name,
            slug=data.slug,
            settings=dict(data.settings),
            created_at=now,
            updated_at=now,
        )
        return await self._tenants.add(tenant)


class ListTenants:
    def __init__(self, tenants: TenantRepository) -> None:
        self._tenants = tenants

    async def execute(
        self, ctx: RequestContext, page: int, per_page: int
    ) -> tuple[list[Tenant], int]:
        if not ctx.role.can_manage_tenants():
            raise PermissionDenied("only super_admin can list tenants")
        return await self._tenants.list(limit=per_page, offset=(page - 1) * per_page)


class GetTenant:
    def __init__(self, tenants: TenantRepository) -> None:
        self._tenants = tenants

    async def execute(self, ctx: RequestContext, tenant_id: UUID) -> Tenant:
        if ctx.role is Role.SUPER_ADMIN:
            pass
        elif ctx.role is Role.TENANT_ADMIN:
            if tenant_id != ctx.tenant_id:
                raise ScopeViolation("tenant out of scope")
        else:
            raise PermissionDenied("role cannot read tenants")
        tenant = await self._tenants.get(tenant_id)
        if tenant is None:
            raise EntityNotFound("tenant not found")
        return tenant


class UpdateTenant:
    def __init__(self, tenants: TenantRepository, clock: Clock) -> None:
        self._tenants = tenants
        self._clock = clock

    async def execute(self, ctx: RequestContext, tenant_id: UUID, changes: TenantChanges) -> Tenant:
        if ctx.role is Role.SUPER_ADMIN:
            pass
        elif ctx.role is Role.TENANT_ADMIN:
            if tenant_id != ctx.tenant_id:
                raise ScopeViolation("tenant out of scope")
            if changes.status is not None:
                raise PermissionDenied("tenant admin cannot change tenant status")
        else:
            raise PermissionDenied("role cannot update tenants")

        tenant = await self._tenants.get(tenant_id)
        if tenant is None:
            raise EntityNotFound("tenant not found")

        if changes.name is not None:
            tenant.name = changes.name
        if changes.status is not None:
            if changes.status not in TENANT_STATUSES:
                raise DomainValidationError(f"invalid tenant status: {changes.status}")
            tenant.status = changes.status
        if changes.settings is not None:
            tenant.settings = dict(changes.settings)
        tenant.updated_at = self._clock.now()
        return await self._tenants.update(tenant)


class DeleteTenant:
    def __init__(self, tenants: TenantRepository, clock: Clock) -> None:
        self._tenants = tenants
        self._clock = clock

    async def execute(self, ctx: RequestContext, tenant_id: UUID) -> None:
        if not ctx.role.can_manage_tenants():
            raise PermissionDenied("only super_admin can delete tenants")
        tenant = await self._tenants.get(tenant_id)
        if tenant is None:
            raise EntityNotFound("tenant not found")
        now = self._clock.now()
        tenant.deleted_at = now
        tenant.updated_at = now
        await self._tenants.update(tenant)
