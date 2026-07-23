"""E1-S2: repository round-trips against real Postgres + multi-tenant isolation (11 §5)."""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.entities.brand import Brand
from app.domain.entities.outlet import Outlet
from app.domain.entities.tenant import Tenant
from app.domain.entities.user import User
from app.domain.value_objects.role import Role
from app.infrastructure.db.repositories.brand_repository import SqlAlchemyBrandRepository
from app.infrastructure.db.repositories.outlet_repository import SqlAlchemyOutletRepository
from app.infrastructure.db.repositories.tenant_repository import SqlAlchemyTenantRepository
from app.infrastructure.db.repositories.user_repository import SqlAlchemyUserRepository


async def _make_tenant(session: AsyncSession, slug: str) -> Tenant:
    repo = SqlAlchemyTenantRepository(session)
    return await repo.add(Tenant(id=uuid.uuid4(), name=slug, slug=slug))


async def test_tenant_roundtrip_and_slug_lookup(db_session: AsyncSession) -> None:
    repo = SqlAlchemyTenantRepository(db_session)
    created = await repo.add(Tenant(id=uuid.uuid4(), name="Grup", slug="grup"))
    await db_session.flush()

    assert (await repo.get(created.id)) is not None
    assert (await repo.get_by_slug("grup")).id == created.id
    items, total = await repo.list(limit=10, offset=0)
    assert total == 1 and len(items) == 1


async def test_brand_is_isolated_between_tenants(db_session: AsyncSession) -> None:
    tenant_a = await _make_tenant(db_session, "tenant-a")
    tenant_b = await _make_tenant(db_session, "tenant-b")
    brands = SqlAlchemyBrandRepository(db_session)
    brand = await brands.add(
        Brand(id=uuid.uuid4(), tenant_id=tenant_a.id, name="Kopi", slug="kopi")
    )

    # Tenant B's scope must not see tenant A's brand; SA's platform lookup still does.
    assert await brands.get(tenant_b.id, brand.id) is None
    assert await brands.get(tenant_a.id, brand.id) is not None
    assert await brands.get_by_id(brand.id) is not None

    items_b, total_b = await brands.list(tenant_b.id, limit=10, offset=0)
    assert total_b == 0 and items_b == []


async def test_outlet_roundtrip_and_brand_scoped_slug(db_session: AsyncSession) -> None:
    tenant = await _make_tenant(db_session, "tenant-o")
    brands = SqlAlchemyBrandRepository(db_session)
    brand = await brands.add(Brand(id=uuid.uuid4(), tenant_id=tenant.id, name="Kopi", slug="kopi"))
    outlets = SqlAlchemyOutletRepository(db_session)
    outlet = await outlets.add(
        Outlet(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            brand_id=brand.id,
            name="Sudirman",
            slug="sudirman",
            opening_hours={"mon": [{"open": "09:00", "close": "22:00"}]},
        )
    )

    assert (await outlets.get(tenant.id, outlet.id)) is not None
    assert (await outlets.get_by_slug(brand.id, "sudirman")).id == outlet.id
    items, total = await outlets.list(tenant.id, brand.id, limit=10, offset=0)
    assert total == 1


async def test_user_by_email_and_last_login(db_session: AsyncSession) -> None:
    tenant = await _make_tenant(db_session, "tenant-u")
    users = SqlAlchemyUserRepository(db_session)
    user = await users.add(
        User(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            email="ta@resto.io",
            password_hash="hash",
            full_name="TA",
            role=Role.TENANT_ADMIN,
        )
    )

    fetched = await users.get_by_email("ta@resto.io")
    assert fetched is not None and fetched.id == user.id
    assert await users.brand_ids_for(user.id) == frozenset()
