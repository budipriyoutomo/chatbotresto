"""E3-S1/S2/S3: catalog repositories vs real Postgres + multi-tenant isolation (11 §5)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.application.ports.repositories import FaqFilters, MenuFilters, PromotionFilters
from app.domain.entities.brand import Brand
from app.domain.entities.faq import Faq
from app.domain.entities.menu_item import MenuItem
from app.domain.entities.outlet import Outlet
from app.domain.entities.promotion import Promotion
from app.domain.entities.tenant import Tenant
from app.domain.value_objects.money import Money
from app.infrastructure.db.repositories.brand_repository import SqlAlchemyBrandRepository
from app.infrastructure.db.repositories.faq_repository import SqlAlchemyFaqRepository
from app.infrastructure.db.repositories.menu_repository import SqlAlchemyMenuRepository
from app.infrastructure.db.repositories.outlet_repository import SqlAlchemyOutletRepository
from app.infrastructure.db.repositories.promotion_repository import SqlAlchemyPromotionRepository
from app.infrastructure.db.repositories.tenant_repository import SqlAlchemyTenantRepository

NOW = datetime(2026, 7, 22, 9, 0, tzinfo=UTC)


async def _make_brand(session: AsyncSession, slug: str) -> Brand:
    tenant = await SqlAlchemyTenantRepository(session).add(
        Tenant(id=uuid.uuid4(), name=slug, slug=slug)
    )
    return await SqlAlchemyBrandRepository(session).add(
        Brand(id=uuid.uuid4(), tenant_id=tenant.id, name=slug, slug=f"brand-{slug}")
    )


async def _make_outlet(session: AsyncSession, brand: Brand, slug: str) -> Outlet:
    return await SqlAlchemyOutletRepository(session).add(
        Outlet(
            id=uuid.uuid4(),
            tenant_id=brand.tenant_id,
            brand_id=brand.id,
            name=slug,
            slug=slug,
        )
    )


def _menu(brand: Brand, name: str, *, outlet_id: uuid.UUID | None = None, **kw: object) -> MenuItem:
    return MenuItem(
        id=uuid.uuid4(),
        tenant_id=brand.tenant_id,
        brand_id=brand.id,
        outlet_id=outlet_id,
        name=name,
        price=kw.pop("price", Money(Decimal("24000.00"))),  # type: ignore[arg-type]
        **kw,  # type: ignore[arg-type]
    )


async def test_menu_roundtrip_keeps_price_and_currency(db_session: AsyncSession) -> None:
    brand = await _make_brand(db_session, "kopi")
    menus = SqlAlchemyMenuRepository(db_session)

    stored = await menus.add(
        _menu(brand, "Es Kopi Susu", price=Money(Decimal("24000.50"), "IDR"), category="Minuman")
    )
    fetched = await menus.get(brand.tenant_id, stored.id)

    assert fetched is not None
    assert fetched.price == Money(Decimal("24000.50"), "IDR")
    assert fetched.category == "Minuman"


async def test_menu_is_isolated_between_tenants(db_session: AsyncSession) -> None:
    brand_a = await _make_brand(db_session, "tenant-ma")
    brand_b = await _make_brand(db_session, "tenant-mb")
    menus = SqlAlchemyMenuRepository(db_session)
    item = await menus.add(_menu(brand_a, "Es Kopi Susu"))

    assert await menus.get(brand_b.tenant_id, item.id) is None
    assert await menus.get(brand_a.tenant_id, item.id) is not None

    rows, total = await menus.list(brand_b.tenant_id, MenuFilters(), limit=20, offset=0)
    assert (rows, total) == ([], 0)


async def test_menu_filters_and_search_escape_wildcards(db_session: AsyncSession) -> None:
    brand = await _make_brand(db_session, "filter")
    outlet = await _make_outlet(db_session, brand, "sudirman")
    menus = SqlAlchemyMenuRepository(db_session)
    await menus.add(_menu(brand, "Es Kopi Susu", category="Minuman"))
    await menus.add(_menu(brand, "Nasi Goreng", category="Makanan", is_available=False))
    await menus.add(_menu(brand, "Kopi Tubruk", outlet_id=outlet.id, category="Minuman"))
    await menus.add(_menu(brand, "Paket 100% Halal", category="Makanan"))

    by_category, _ = await menus.list(
        brand.tenant_id, MenuFilters(category="Minuman"), limit=20, offset=0
    )
    by_availability, _ = await menus.list(
        brand.tenant_id, MenuFilters(is_available=False), limit=20, offset=0
    )
    by_outlet, _ = await menus.list(
        brand.tenant_id, MenuFilters(outlet_id=outlet.id), limit=20, offset=0
    )
    by_search, _ = await menus.list(brand.tenant_id, MenuFilters(search="kopi"), limit=20, offset=0)
    wildcard, _ = await menus.list(brand.tenant_id, MenuFilters(search="100%"), limit=20, offset=0)

    assert [m.name for m in by_category] == ["Es Kopi Susu", "Kopi Tubruk"]
    assert [m.name for m in by_availability] == ["Nasi Goreng"]
    assert [m.name for m in by_outlet] == ["Kopi Tubruk"]
    assert {m.name for m in by_search} == {"Es Kopi Susu", "Kopi Tubruk"}
    assert [m.name for m in wildcard] == ["Paket 100% Halal"]


async def test_menu_soft_delete_hides_the_row(db_session: AsyncSession) -> None:
    brand = await _make_brand(db_session, "hapus")
    menus = SqlAlchemyMenuRepository(db_session)
    item = await menus.add(_menu(brand, "Es Kopi Susu"))

    item.deleted_at = NOW
    await menus.update(brand.tenant_id, item)

    assert await menus.get(brand.tenant_id, item.id) is None
    assert await menus.get_by_id(item.id) is None
    _, total = await menus.list(brand.tenant_id, MenuFilters(), limit=20, offset=0)
    assert total == 0


async def test_list_for_outlet_returns_brand_defaults_plus_own_rows(
    db_session: AsyncSession,
) -> None:
    """E5-S1 context query: never another outlet's rows, never another tenant's."""
    brand = await _make_brand(db_session, "konteks")
    mine = await _make_outlet(db_session, brand, "sudirman")
    theirs = await _make_outlet(db_session, brand, "thamrin")
    other_brand = await _make_brand(db_session, "konteks-lain")
    menus = SqlAlchemyMenuRepository(db_session)
    await menus.add(_menu(brand, "Default Brand"))
    await menus.add(_menu(brand, "Punya Saya", outlet_id=mine.id))
    await menus.add(_menu(brand, "Punya Cabang Lain", outlet_id=theirs.id))
    await menus.add(_menu(other_brand, "Brand Lain"))

    rows = await menus.list_for_outlet(brand.tenant_id, brand.id, mine.id)
    foreign = await menus.list_for_outlet(other_brand.tenant_id, brand.id, mine.id)

    assert {m.name for m in rows} == {"Default Brand", "Punya Saya"}
    assert foreign == []


async def test_faq_is_isolated_and_sorted(db_session: AsyncSession) -> None:
    brand_a = await _make_brand(db_session, "tenant-fa")
    brand_b = await _make_brand(db_session, "tenant-fb")
    faqs = SqlAlchemyFaqRepository(db_session)
    second = await faqs.add(
        Faq(
            id=uuid.uuid4(),
            tenant_id=brand_a.tenant_id,
            brand_id=brand_a.id,
            outlet_id=None,
            question="Kedua?",
            answer="B",
            sort_order=2,
        )
    )
    await faqs.add(
        Faq(
            id=uuid.uuid4(),
            tenant_id=brand_a.tenant_id,
            brand_id=brand_a.id,
            outlet_id=None,
            question="Pertama?",
            answer="A",
            sort_order=1,
        )
    )
    await faqs.add(
        Faq(
            id=uuid.uuid4(),
            tenant_id=brand_a.tenant_id,
            brand_id=brand_a.id,
            outlet_id=None,
            question="Nonaktif?",
            answer="C",
            is_active=False,
            sort_order=3,
        )
    )

    rows, total = await faqs.list(brand_a.tenant_id, FaqFilters(), limit=20, offset=0)
    active, _ = await faqs.list(brand_a.tenant_id, FaqFilters(is_active=True), limit=20, offset=0)

    assert total == 3
    assert [f.question for f in rows] == ["Pertama?", "Kedua?", "Nonaktif?"]
    assert [f.question for f in active] == ["Pertama?", "Kedua?"]
    assert await faqs.get(brand_b.tenant_id, second.id) is None


async def test_promotion_active_filter_matches_the_domain_rule(db_session: AsyncSession) -> None:
    brand = await _make_brand(db_session, "promo")
    promotions = SqlAlchemyPromotionRepository(db_session)

    def promo(title: str, starts: datetime, ends: datetime | None, active: bool) -> Promotion:
        return Promotion(
            id=uuid.uuid4(),
            tenant_id=brand.tenant_id,
            brand_id=brand.id,
            outlet_id=None,
            title=title,
            description="x",
            starts_at=starts,
            ends_at=ends,
            is_active=active,
        )

    rows = [
        promo("Berjalan", datetime(2026, 7, 1, tzinfo=UTC), datetime(2026, 8, 1, tzinfo=UTC), True),
        promo("Terbuka", datetime(2026, 7, 1, tzinfo=UTC), None, True),
        promo("Lewat", datetime(2026, 1, 1, tzinfo=UTC), datetime(2026, 2, 1, tzinfo=UTC), True),
        promo("Belum", datetime(2026, 12, 1, tzinfo=UTC), None, True),
        promo("Nonaktif", datetime(2026, 7, 1, tzinfo=UTC), None, False),
    ]
    for row in rows:
        await promotions.add(row)

    running, total = await promotions.list(
        brand.tenant_id, PromotionFilters(active=True, running_at=NOW), limit=20, offset=0
    )
    not_running, _ = await promotions.list(
        brand.tenant_id, PromotionFilters(active=False, running_at=NOW), limit=20, offset=0
    )

    # The SQL predicate and Promotion.is_running_at must agree, or the AI context would show
    # promos the API hides (and vice versa).
    assert {p.title for p in running} == {r.title for r in rows if r.is_running_at(NOW)}
    assert {p.title for p in running} == {"Berjalan", "Terbuka"}
    assert {p.title for p in not_running} == {"Lewat", "Belum", "Nonaktif"}
    assert total == 2


async def test_promotion_is_isolated_between_tenants(db_session: AsyncSession) -> None:
    brand_a = await _make_brand(db_session, "tenant-pa")
    brand_b = await _make_brand(db_session, "tenant-pb")
    promotions = SqlAlchemyPromotionRepository(db_session)
    promo = await promotions.add(
        Promotion(
            id=uuid.uuid4(),
            tenant_id=brand_a.tenant_id,
            brand_id=brand_a.id,
            outlet_id=None,
            title="Diskon Jumat",
            description="Diskon 20%",
            starts_at=datetime(2026, 7, 1, tzinfo=UTC),
        )
    )

    assert await promotions.get(brand_b.tenant_id, promo.id) is None
    assert await promotions.get(brand_a.tenant_id, promo.id) is not None
    _, total = await promotions.list(brand_b.tenant_id, PromotionFilters(), limit=20, offset=0)
    assert total == 0
