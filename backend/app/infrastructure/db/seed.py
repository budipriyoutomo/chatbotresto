"""Seed demo data for local development and integration tests (05 §7).

Idempotent: safe to run repeatedly. Creates 1 tenant, 2 brands, 3 outlets, and one user
per RBAC role (05-Database-Design.md §7). Run with: ``python -m app.infrastructure.db.seed``.
"""

from __future__ import annotations

import asyncio

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.value_objects.role import Role
from app.infrastructure.config import get_settings
from app.infrastructure.db.models.identity import (
    UserBrandAssignment,
    UserModel,
    UserOutletAssignment,
)
from app.infrastructure.db.models.organization import BrandModel, OutletModel, TenantModel
from app.infrastructure.db.session import create_engine, create_session_factory
from app.infrastructure.security.password_hasher import Argon2PasswordHasher

DEMO_PASSWORD = "demo-password-123"  # noqa: S105 - local seed credential, not a real secret
_HASHER = Argon2PasswordHasher()


async def _get_or_create_tenant(session: AsyncSession) -> TenantModel:
    existing = (
        await session.execute(select(TenantModel).where(TenantModel.slug == "grup-demo"))
    ).scalar_one_or_none()
    if existing is not None:
        return existing
    tenant = TenantModel(name="Grup Demo", slug="grup-demo", status="active", settings={})
    session.add(tenant)
    await session.flush()
    return tenant


async def _get_or_create_user(
    session: AsyncSession, email: str, role: Role, tenant_id: object, full_name: str
) -> UserModel:
    existing = (
        await session.execute(select(UserModel).where(UserModel.email == email))
    ).scalar_one_or_none()
    if existing is not None:
        return existing
    user = UserModel(
        tenant_id=tenant_id,
        email=email,
        password_hash=_HASHER.hash(DEMO_PASSWORD),
        full_name=full_name,
        role=role.value,
    )
    session.add(user)
    await session.flush()
    return user


async def _get_or_create_brand(
    session: AsyncSession, tenant_id: object, name: str, slug: str
) -> BrandModel:
    existing = (
        await session.execute(
            select(BrandModel).where(BrandModel.tenant_id == tenant_id, BrandModel.slug == slug)
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing
    brand = BrandModel(tenant_id=tenant_id, name=name, slug=slug)
    session.add(brand)
    await session.flush()
    return brand


async def _get_or_create_outlet(
    session: AsyncSession, tenant_id: object, brand_id: object, name: str, slug: str
) -> OutletModel:
    existing = (
        await session.execute(
            select(OutletModel).where(OutletModel.brand_id == brand_id, OutletModel.slug == slug)
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing
    outlet = OutletModel(
        tenant_id=tenant_id,
        brand_id=brand_id,
        name=name,
        slug=slug,
        opening_hours={"mon": [{"open": "09:00", "close": "22:00"}]},
        timezone="Asia/Jakarta",
    )
    session.add(outlet)
    await session.flush()
    return outlet


async def _ensure_brand_assignment(
    session: AsyncSession, user_id: object, brand_id: object
) -> None:
    existing = (
        await session.execute(
            select(UserBrandAssignment).where(
                UserBrandAssignment.user_id == user_id,
                UserBrandAssignment.brand_id == brand_id,
            )
        )
    ).scalar_one_or_none()
    if existing is None:
        session.add(UserBrandAssignment(user_id=user_id, brand_id=brand_id))


async def _ensure_outlet_assignment(
    session: AsyncSession, user_id: object, outlet_id: object
) -> None:
    existing = (
        await session.execute(
            select(UserOutletAssignment).where(
                UserOutletAssignment.user_id == user_id,
                UserOutletAssignment.outlet_id == outlet_id,
            )
        )
    ).scalar_one_or_none()
    if existing is None:
        session.add(UserOutletAssignment(user_id=user_id, outlet_id=outlet_id))


async def seed(session: AsyncSession) -> None:
    tenant = await _get_or_create_tenant(session)

    await _get_or_create_user(session, "sa@demo.io", Role.SUPER_ADMIN, None, "Super Admin")
    await _get_or_create_user(session, "ta@demo.io", Role.TENANT_ADMIN, tenant.id, "Tenant Admin")
    bm = await _get_or_create_user(
        session, "bm@demo.io", Role.BRAND_MANAGER, tenant.id, "Brand Manager"
    )
    om = await _get_or_create_user(
        session, "om@demo.io", Role.OUTLET_MANAGER, tenant.id, "Outlet Manager"
    )

    kopi = await _get_or_create_brand(session, tenant.id, "Kopi Demo", "kopi-demo")
    resto = await _get_or_create_brand(session, tenant.id, "Resto Demo", "resto-demo")

    sudirman = await _get_or_create_outlet(session, tenant.id, kopi.id, "Kopi Sudirman", "sudirman")
    await _get_or_create_outlet(session, tenant.id, kopi.id, "Kopi Thamrin", "thamrin")
    await _get_or_create_outlet(session, tenant.id, resto.id, "Resto Kemang", "kemang")

    await _ensure_brand_assignment(session, bm.id, kopi.id)
    await _ensure_outlet_assignment(session, om.id, sudirman.id)


async def _main() -> None:
    settings = get_settings()
    engine = create_engine(settings)
    factory = create_session_factory(engine)
    async with factory() as session:
        await seed(session)
        await session.commit()
    await engine.dispose()
    print(f"Seed complete. Demo users sa/ta/bm/om@demo.io, password: {DEMO_PASSWORD}")


if __name__ == "__main__":
    asyncio.run(_main())
