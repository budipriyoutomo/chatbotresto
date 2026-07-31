"""E5-S1: build the outlet context block — override resolved, promo per tz, habis berlabel."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from app.application.use_cases.messaging.build_outlet_context import BuildOutletContext
from app.domain.entities.brand import Brand
from app.domain.entities.faq import Faq
from app.domain.entities.menu_item import MenuItem
from app.domain.entities.outlet import Outlet
from app.domain.entities.promotion import Promotion
from app.domain.errors import EntityNotFound
from app.domain.value_objects.money import Money
from tests.fakes import (
    FakeBrandRepository,
    FakeClock,
    FakeFaqRepository,
    FakeMenuRepository,
    FakeOutletRepository,
    FakePromotionRepository,
)

TENANT = uuid.uuid4()
OTHER_TENANT = uuid.uuid4()
NOW = datetime(2026, 7, 22, 9, 0, tzinfo=UTC)  # 16:00 di Asia/Jakarta

BRAND = Brand(id=uuid.uuid4(), tenant_id=TENANT, name="Kopi Kita", slug="kopi-kita")
OUTLET = Outlet(
    id=uuid.uuid4(),
    tenant_id=TENANT,
    brand_id=BRAND.id,
    name="Sudirman",
    slug="sudirman",
    address="Jl. Sudirman 1",
    phone="6281100000001",
    opening_hours={"mon": [{"open": "09:00", "close": "22:00"}]},
    timezone="Asia/Jakarta",
)
OTHER_OUTLET = Outlet(
    id=uuid.uuid4(),
    tenant_id=TENANT,
    brand_id=BRAND.id,
    name="Thamrin",
    slug="thamrin",
)


def menu(name: str, *, outlet_id: uuid.UUID | None = None, **kw: object) -> MenuItem:
    return MenuItem(
        id=uuid.uuid4(),
        tenant_id=TENANT,
        brand_id=BRAND.id,
        outlet_id=outlet_id,
        name=name,
        price=kw.pop("price", Money(Decimal("24000.00"))),  # type: ignore[arg-type]
        **kw,  # type: ignore[arg-type]
    )


def faq(question: str, answer: str, *, outlet_id: uuid.UUID | None = None, **kw: object) -> Faq:
    return Faq(
        id=uuid.uuid4(),
        tenant_id=TENANT,
        brand_id=BRAND.id,
        outlet_id=outlet_id,
        question=question,
        answer=answer,
        **kw,  # type: ignore[arg-type]
    )


def promo(
    title: str,
    *,
    starts: datetime = datetime(2026, 7, 1, tzinfo=UTC),
    ends: datetime | None = datetime(2026, 8, 1, tzinfo=UTC),
    outlet_id: uuid.UUID | None = None,
    **kw: object,
) -> Promotion:
    return Promotion(
        id=uuid.uuid4(),
        tenant_id=TENANT,
        brand_id=BRAND.id,
        outlet_id=outlet_id,
        title=title,
        description=kw.pop("description", "Diskon 20%"),  # type: ignore[arg-type]
        starts_at=starts,
        ends_at=ends,
        **kw,  # type: ignore[arg-type]
    )


def build(
    *,
    menus: list[MenuItem] | None = None,
    faqs: list[Faq] | None = None,
    promotions: list[Promotion] | None = None,
    outlets: list[Outlet] | None = None,
) -> BuildOutletContext:
    return BuildOutletContext(
        FakeOutletRepository(outlets if outlets is not None else [OUTLET, OTHER_OUTLET]),
        FakeBrandRepository([BRAND]),
        FakeMenuRepository(menus or []),
        FakeFaqRepository(faqs or []),
        FakePromotionRepository(promotions or []),
        FakeClock(NOW),
    )


class TestBuildOutletContext:
    async def test_profile_comes_from_outlet_and_brand(self) -> None:
        context = await build().execute(TENANT, OUTLET.id)

        assert context.profile.name == "Sudirman"
        assert context.profile.brand_name == "Kopi Kita"
        assert context.profile.address == "Jl. Sudirman 1"
        assert context.profile.phone == "6281100000001"
        assert context.profile.timezone == "Asia/Jakarta"

    async def test_unknown_outlet_is_not_found(self) -> None:
        with pytest.raises(EntityNotFound):
            await build().execute(TENANT, uuid.uuid4())

    async def test_outlet_of_another_tenant_is_not_found(self) -> None:
        with pytest.raises(EntityNotFound):
            await build().execute(OTHER_TENANT, OUTLET.id)

    async def test_outlet_menu_overrides_the_brand_default(self) -> None:
        brand_row = menu("Es Kopi Susu", price=Money(Decimal("24000.00")))
        outlet_row = menu("Es Kopi Susu", outlet_id=OUTLET.id, price=Money(Decimal("26000.00")))

        context = await build(menus=[brand_row, outlet_row]).execute(TENANT, OUTLET.id)

        assert [(m.name, m.price.amount) for m in context.menu] == [
            ("Es Kopi Susu", Decimal("26000.00"))
        ]

    async def test_menu_of_another_outlet_never_enters_the_context(self) -> None:
        mine = menu("Nasi Goreng")
        theirs = menu("Menu Cabang Lain", outlet_id=OTHER_OUTLET.id)

        context = await build(menus=[mine, theirs]).execute(TENANT, OUTLET.id)

        assert [m.name for m in context.menu] == ["Nasi Goreng"]
        assert "Menu Cabang Lain" not in context.render()

    async def test_sold_out_item_stays_in_context(self) -> None:
        context = await build(menus=[menu("Kopi Tubruk", is_available=False)]).execute(
            TENANT, OUTLET.id
        )

        assert [m.name for m in context.menu] == ["Kopi Tubruk"]

    async def test_only_active_faqs_are_included(self) -> None:
        context = await build(
            faqs=[
                faq("Apakah ada parkir?", "Ada, gratis."),
                faq("Sudah tidak berlaku?", "-", is_active=False),
            ]
        ).execute(TENANT, OUTLET.id)

        assert [f.question for f in context.faqs] == ["Apakah ada parkir?"]

    async def test_outlet_faq_overrides_the_brand_default(self) -> None:
        context = await build(
            faqs=[
                faq("Apakah ada parkir?", "Ada, gratis."),
                faq("Apakah ada parkir?", "Parkir motor saja.", outlet_id=OUTLET.id),
            ]
        ).execute(TENANT, OUTLET.id)

        assert [f.answer for f in context.faqs] == ["Parkir motor saja."]

    async def test_only_promos_running_now_are_included(self) -> None:
        context = await build(
            promotions=[
                promo("Berjalan"),
                promo("Lewat", starts=datetime(2026, 1, 1, tzinfo=UTC), ends=NOW.replace(month=2)),
                promo("Belum mulai", starts=datetime(2026, 12, 1, tzinfo=UTC), ends=None),
                promo("Nonaktif", is_active=False),
            ]
        ).execute(TENANT, OUTLET.id)

        assert [p.title for p in context.promotions] == ["Berjalan"]

    async def test_local_now_uses_the_outlet_timezone(self) -> None:
        context = await build().execute(TENANT, OUTLET.id)

        assert context.now_local.hour == 16  # 09:00 UTC = 16:00 WIB
        assert context.now_local.utcoffset() is not None


class TestRenderContextBlock:
    async def test_block_is_delimited_and_carries_every_section(self) -> None:
        context = await build(
            menus=[menu("Es Kopi Susu", category="Minuman", description="Gula aren")],
            faqs=[faq("Apakah ada parkir?", "Ada, gratis.")],
            promotions=[promo("Diskon Jumat", **{"terms": "Maks 1x"})],
        ).execute(TENANT, OUTLET.id)

        block = context.render()

        assert block.startswith("=== DATA OUTLET")
        assert block.rstrip().endswith("=== AKHIR DATA OUTLET ===")
        for marker in ("[PROFIL]", "[MENU]", "[PROMO AKTIF]", "[FAQ]"):
            assert marker in block

    async def test_profile_lists_opening_hours_per_day(self) -> None:
        block = (await build().execute(TENANT, OUTLET.id)).render()

        assert "Sudirman (Kopi Kita)" in block
        assert "mon: 09:00-22:00" in block
        assert "tue: tutup" in block
        assert "Asia/Jakarta" in block

    async def test_menu_line_shows_price_availability_and_category(self) -> None:
        block = (
            await build(
                menus=[
                    menu("Es Kopi Susu", category="Minuman", description="Gula aren"),
                    menu("Kopi Tubruk", category="Minuman", is_available=False),
                    menu("Nasi Goreng"),
                ]
            ).execute(TENANT, OUTLET.id)
        ).render()

        assert "# Minuman" in block
        assert "Es Kopi Susu | IDR 24000.00 | tersedia | Gula aren" in block
        assert "Kopi Tubruk | IDR 24000.00 | sedang habis" in block
        assert "# Tanpa kategori" in block

    async def test_promo_period_is_rendered_in_outlet_timezone(self) -> None:
        block = (
            await build(promotions=[promo("Diskon Jumat")]).execute(TENANT, OUTLET.id)
        ).render()

        # 2026-07-01T00:00Z = 07:00 WIB; 2026-08-01T00:00Z = 07:00 WIB.
        assert "2026-07-01 07:00 s/d 2026-08-01 07:00" in block

    async def test_open_ended_promo_says_so(self) -> None:
        block = (
            await build(promotions=[promo("Selamanya", ends=None)]).execute(TENANT, OUTLET.id)
        ).render()

        assert "s/d tanpa batas" in block

    async def test_empty_sections_say_no_data_instead_of_being_blank(self) -> None:
        block = (await build().execute(TENANT, OUTLET.id)).render()

        assert block.count("(tidak ada data)") == 3  # menu, promo, faq
