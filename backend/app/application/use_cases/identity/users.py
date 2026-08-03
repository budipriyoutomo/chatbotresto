"""E2-S4: user CRUD inside a tenant, plus BM/OM scope assignments (15 §1, 07 §4).

Three rules carry most of the weight here:

* **Nobody grows a super_admin except a super_admin.** It is the only cross-tenant role, so a
  tenant admin able to mint one would escape their own tenant (15 §1).
* **The new user's tenant comes from the caller, not the body.** A tenant admin's `tenant_id`
  is taken from their token and the body's is ignored outright (AGENTS §7 #2); only a super
  admin, who has no tenant of their own, names one explicitly.
* **Assignments cannot point outside the tenant.** A brand/outlet that is not the user's own
  reads as *not found* rather than *forbidden*, like every other cross-tenant miss (07 §1).

Reads here go through ``get_in_tenant``, not ``get``: the unscoped ``get`` exists for
authentication, where the row is what establishes the tenant (11 §5), and must not be the
lookup an admin endpoint reaches for.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from uuid import UUID, uuid4

from app.application.context import RequestContext
from app.application.ports.clock import Clock
from app.application.ports.repositories import (
    BrandRepository,
    OutletRepository,
    UserRepository,
)
from app.application.ports.security import PasswordHasher
from app.domain.entities.user import User
from app.domain.errors import (
    DomainValidationError,
    EntityNotFound,
    PermissionDenied,
    ResourceConflict,
)
from app.domain.value_objects.role import Role

# 07 §4 (catatan users). Length is the only rule: a composition policy pushes operators toward
# predictable substitutions without buying much.
MIN_PASSWORD_LENGTH = 12


@dataclass(frozen=True)
class NewUser:
    email: str
    password: str
    full_name: str
    role: Role
    # Only honoured for a super_admin caller; a tenant admin always creates into their own.
    tenant_id: UUID | None = None
    brand_ids: frozenset[UUID] = field(default_factory=frozenset)
    outlet_ids: frozenset[UUID] = field(default_factory=frozenset)


@dataclass(frozen=True)
class UserChanges:
    full_name: str | None = None
    password: str | None = None
    is_active: bool | None = None
    role: Role | None = None
    # None means "leave as is"; an empty frozenset means "clear all assignments".
    brand_ids: frozenset[UUID] | None = None
    outlet_ids: frozenset[UUID] | None = None


def _require_manage(ctx: RequestContext) -> None:
    if not ctx.role.can_manage_users():
        raise PermissionDenied("role cannot manage users")


def _guard_super_admin(ctx: RequestContext, role: Role | None) -> None:
    if role is Role.SUPER_ADMIN and not ctx.is_super_admin:
        raise PermissionDenied("only a super_admin can grant the super_admin role")


def _validate_password(password: str) -> None:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise DomainValidationError(f"password must be at least {MIN_PASSWORD_LENGTH} characters")


class _AssignmentResolver:
    """Validates that a role's assignments exist, belong to the tenant, and fit the role."""

    def __init__(self, brands: BrandRepository, outlets: OutletRepository) -> None:
        self._brands = brands
        self._outlets = outlets

    async def check(
        self,
        tenant_id: UUID | None,
        role: Role,
        brand_ids: frozenset[UUID],
        outlet_ids: frozenset[UUID],
    ) -> None:
        allowed_brands = role is Role.BRAND_MANAGER
        allowed_outlets = role is Role.OUTLET_MANAGER
        if brand_ids and not allowed_brands:
            raise DomainValidationError(f"{role.value} cannot hold brand assignments")
        if outlet_ids and not allowed_outlets:
            raise DomainValidationError(f"{role.value} cannot hold outlet assignments")
        if tenant_id is None:
            return
        for brand_id in brand_ids:
            if await self._brands.get(tenant_id, brand_id) is None:
                raise EntityNotFound("brand not found")
        for outlet_id in outlet_ids:
            if await self._outlets.get(tenant_id, outlet_id) is None:
                raise EntityNotFound("outlet not found")


class CreateUser:
    def __init__(
        self,
        users: UserRepository,
        brands: BrandRepository,
        outlets: OutletRepository,
        hasher: PasswordHasher,
        clock: Clock,
    ) -> None:
        self._users = users
        self._assignments = _AssignmentResolver(brands, outlets)
        self._hasher = hasher
        self._clock = clock

    async def execute(self, ctx: RequestContext, data: NewUser) -> User:
        _require_manage(ctx)
        _guard_super_admin(ctx, data.role)
        _validate_password(data.password)

        tenant_id = self._target_tenant(ctx, data)
        await self._assignments.check(tenant_id, data.role, data.brand_ids, data.outlet_ids)
        if await self._users.get_by_email(data.email) is not None:
            raise ResourceConflict(f"email already registered: {data.email}")

        now = self._clock.now()
        user = await self._users.add(
            User(
                id=uuid4(),
                tenant_id=tenant_id,
                email=data.email,
                password_hash=self._hasher.hash(data.password),
                full_name=data.full_name,
                role=data.role,
                created_at=now,
                updated_at=now,
            )
        )
        await self._users.set_brand_assignments(user.id, data.brand_ids)
        await self._users.set_outlet_assignments(user.id, data.outlet_ids)
        return user

    def _target_tenant(self, ctx: RequestContext, data: NewUser) -> UUID | None:
        if not data.role.requires_tenant:
            return None
        if ctx.is_super_admin:
            if data.tenant_id is None:
                raise DomainValidationError("super_admin must specify tenant_id for this role")
            return data.tenant_id
        # The body's tenant_id is ignored rather than rejected: it is simply not the caller's
        # to choose, and a 400 here would only invite probing for which tenants exist.
        return ctx.require_tenant_id()


class ListUsers:
    def __init__(self, users: UserRepository) -> None:
        self._users = users

    async def execute(
        self, ctx: RequestContext, tenant_id: UUID | None, page: int, per_page: int
    ) -> tuple[list[User], int]:
        _require_manage(ctx)
        scope = _scope_for_list(ctx, tenant_id)
        return await self._users.list(scope, limit=per_page, offset=(page - 1) * per_page)


class GetUser:
    def __init__(self, users: UserRepository) -> None:
        self._users = users

    async def execute(self, ctx: RequestContext, user_id: UUID) -> User:
        _require_manage(ctx)
        return await _load_scoped_user(self._users, ctx, user_id)


class UpdateUser:
    def __init__(
        self,
        users: UserRepository,
        brands: BrandRepository,
        outlets: OutletRepository,
        hasher: PasswordHasher,
        clock: Clock,
    ) -> None:
        self._users = users
        self._assignments = _AssignmentResolver(brands, outlets)
        self._hasher = hasher
        self._clock = clock

    async def execute(self, ctx: RequestContext, user_id: UUID, changes: UserChanges) -> User:
        _require_manage(ctx)
        _guard_super_admin(ctx, changes.role)
        user = await _load_scoped_user(self._users, ctx, user_id)

        role = changes.role or user.role
        brand_ids = changes.brand_ids if changes.brand_ids is not None else None
        outlet_ids = changes.outlet_ids if changes.outlet_ids is not None else None
        if brand_ids is not None or outlet_ids is not None or changes.role is not None:
            await self._assignments.check(
                user.tenant_id,
                role,
                brand_ids if brand_ids is not None else frozenset(),
                outlet_ids if outlet_ids is not None else frozenset(),
            )

        if changes.password is not None:
            _validate_password(changes.password)
            user.password_hash = self._hasher.hash(changes.password)
        if changes.full_name is not None:
            user.full_name = changes.full_name
        if changes.is_active is not None:
            user.is_active = changes.is_active
        if changes.role is not None:
            user.role = changes.role
        user.updated_at = self._clock.now()
        updated = await self._users.update(user)

        if brand_ids is not None:
            await self._users.set_brand_assignments(user.id, brand_ids)
        if outlet_ids is not None:
            await self._users.set_outlet_assignments(user.id, outlet_ids)
        return updated


class DeleteUser:
    def __init__(self, users: UserRepository, clock: Clock) -> None:
        self._users = users
        self._clock = clock

    async def execute(self, ctx: RequestContext, user_id: UUID) -> None:
        _require_manage(ctx)
        user = await _load_scoped_user(self._users, ctx, user_id)
        now = self._clock.now()
        user.deleted_at = now
        user.updated_at = now
        await self._users.update(user)


def _scope_for_list(ctx: RequestContext, tenant_id: UUID | None) -> UUID:
    if ctx.is_super_admin:
        if tenant_id is None:
            raise DomainValidationError("super_admin must specify tenant_id to list users")
        return tenant_id
    return ctx.require_tenant_id()


async def _load_scoped_user(users: UserRepository, ctx: RequestContext, user_id: UUID) -> User:
    if ctx.is_super_admin:
        user = await users.get(user_id)
    else:
        user = await users.get_in_tenant(ctx.require_tenant_id(), user_id)
    if user is None:
        raise EntityNotFound("user not found")
    return user
