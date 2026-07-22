"""E1-S2: the demo seed runs cleanly and is idempotent against real Postgres."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.db.models.identity import UserModel
from app.infrastructure.db.models.organization import BrandModel, OutletModel, TenantModel
from app.infrastructure.db.seed import seed


async def test_seed_creates_expected_rows_and_is_idempotent(db_session: AsyncSession) -> None:
    await seed(db_session)
    await seed(db_session)  # second run must not duplicate

    tenants = (await db_session.execute(select(func.count()).select_from(TenantModel))).scalar_one()
    brands = (await db_session.execute(select(func.count()).select_from(BrandModel))).scalar_one()
    outlets = (await db_session.execute(select(func.count()).select_from(OutletModel))).scalar_one()
    users = (await db_session.execute(select(func.count()).select_from(UserModel))).scalar_one()

    assert tenants == 1
    assert brands == 2
    assert outlets == 3
    assert users == 4
