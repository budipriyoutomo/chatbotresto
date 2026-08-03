"""E3-S1/S2/S3: catalog CRUD use cases — permission, scope (404), validation, filters."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from app.application.context import RequestContext
from app.application.ports.repositories import FaqFilters, MenuFilters, PromotionFilters
from app.application.use_cases.catalog.faqs import (
    CreateFaq,
    DeleteFaq,
    FaqChanges,
    GetFaq,
    ListFaqs,
    NewFaq,
    UpdateFaq,
)
from app.application.use_cases.catalog.menus import (
    CreateMenuItem,
    DeleteMenuItem,
    GetMenuItem,
    ListMenuItems,
    MenuItemChanges,
    NewMenuItem,
    UpdateMenuItem,
)
from app.application.use_cases.catalog.promotions import (
    CreatePromotion,
    DeletePromotion,
    GetPromotion,
    ListPromotions,
    NewPromotion,
    PromotionChanges,
    UpdatePromotion,
)
from app.domain.entities.brand import Brand
from app.domain.entities.outlet import Outlet
from app.domain.errors import DomainValidationError, EntityNotFound, PermissionDenied
from app.domain.value_objects.role import Role
from tests.fakes import (
    FakeBrandRepository,
    FakeClock,
    FakeFaqRepository,
    FakeMenuRepository,
    FakeOutletRepository,
    FakePromotionRepository,
)

TENANT_A = uuid.uuid4()
TENANT_B = uuid.uuid4()

SA = RequestContext(user_id=uuid.uuid4(), role=Role.SUPER_ADMIN, tenant_id=None)
TA = RequestContext(user_id=uuid.uuid4(), role=Role.TENANT_ADMIN, tenant_id=TENANT_A)
TA_B = RequestContext(user_id=uuid.uuid4(), role=Role.TENANT_ADMIN, tenant_id=TENANT_B)
BM = RequestContext(user_id=uuid.uuid4(), role=Role.BRAND_MANAGER, tenant_id=TENANT_A)
OM = RequestContext(user_id=uuid.uuid4(), role=Role.OUTLET_MANAGER, tenant_id=TENANT_A)

NOW = datetime(2026, 7, 22, 9, 0, tzinfo=UTC)


def brand_of(tenant_id: uuid.UUID = TENANT_A, slug: str = "kopi-kita") -> Brand:
    return Brand(id=uuid.uuid4(), tenant_id=tenant_id, name=slug, slug=slug)


def outlet_of(brand: Brand, slug: str = "sudirman") -> Outlet:
    return Outlet(
        id=uuid.uuid4(),
        tenant_id=brand.tenant_id,
        brand_id=brand.id,
        name=slug,
        slug=slug,
    )


class TestCreateMenuItem:
    async def test_ta_creates_brand_level_item_with_tenant_from_brand(self) -> None:
        brand = brand_of()
        brands = FakeBrandRepository([brand])
        menus = FakeMenuRepository()

        item = await CreateMenuItem(menus, brands, FakeOutletRepository(), FakeClock()).execute(
            TA,
            NewMenuItem(
                brand_id=brand.id,
                name="Es Kopi Susu",
                price=Decimal("24000"),
                category="Minuman",
            ),
        )

        assert item.tenant_id == TENANT_A
        assert item.outlet_id is None
        assert item.price.amount == Decimal("24000")
        assert item.price.currency == "IDR"
        assert item.created_at == NOW

    async def test_ta_creates_outlet_local_item(self) -> None:
        brand = brand_of()
        outlet = outlet_of(brand)
        menus = FakeMenuRepository()

        item = await CreateMenuItem(
            menus, FakeBrandRepository([brand]), FakeOutletRepository([outlet]), FakeClock()
        ).execute(
            TA,
            NewMenuItem(
                brand_id=brand.id,
                outlet_id=outlet.id,
                name="Es Kopi Susu",
                price=Decimal("26000"),
            ),
        )

        assert item.outlet_id == outlet.id
        assert item.is_outlet_local is True

    async def test_outlet_from_another_brand_is_rejected(self) -> None:
        brand = brand_of()
        other_brand = brand_of(slug="teh-kita")
        foreign_outlet = outlet_of(other_brand)

        with pytest.raises(DomainValidationError):
            await CreateMenuItem(
                FakeMenuRepository(),
                FakeBrandRepository([brand, other_brand]),
                FakeOutletRepository([foreign_outlet]),
                FakeClock(),
            ).execute(
                TA,
                NewMenuItem(
                    brand_id=brand.id,
                    outlet_id=foreign_outlet.id,
                    name="X",
                    price=Decimal("1000"),
                ),
            )

    async def test_brand_of_another_tenant_is_404(self) -> None:
        foreign_brand = brand_of(TENANT_B)

        with pytest.raises(EntityNotFound):
            await CreateMenuItem(
                FakeMenuRepository(),
                FakeBrandRepository([foreign_brand]),
                FakeOutletRepository(),
                FakeClock(),
            ).execute(TA, NewMenuItem(brand_id=foreign_brand.id, name="X", price=Decimal("1000")))

    async def test_outlet_of_another_tenant_is_404(self) -> None:
        brand = brand_of()
        foreign_brand = brand_of(TENANT_B, slug="lain")
        foreign_outlet = outlet_of(foreign_brand)

        with pytest.raises(EntityNotFound):
            await CreateMenuItem(
                FakeMenuRepository(),
                FakeBrandRepository([brand, foreign_brand]),
                FakeOutletRepository([foreign_outlet]),
                FakeClock(),
            ).execute(
                TA,
                NewMenuItem(
                    brand_id=brand.id, outlet_id=foreign_outlet.id, name="X", price=Decimal("1")
                ),
            )

    async def test_outlet_manager_cannot_write_a_brand_level_row(self) -> None:
        """E3-S4 / 15 §2: baris brand adalah definisi bersama — OM hanya boleh membacanya."""
        brand = brand_of()

        with pytest.raises(PermissionDenied):
            await CreateMenuItem(
                FakeMenuRepository(),
                FakeBrandRepository([brand]),
                FakeOutletRepository(),
                FakeClock(),
            ).execute(OM, NewMenuItem(brand_id=brand.id, name="X", price=Decimal("1000")))

    async def test_brand_manager_without_that_brand_assigned_is_404(self) -> None:
        """Perannya boleh menulis baris brand; brand ini bukan miliknya → 404, bukan 403."""
        brand = brand_of()

        with pytest.raises(EntityNotFound):
            await CreateMenuItem(
                FakeMenuRepository(),
                FakeBrandRepository([brand]),
                FakeOutletRepository(),
                FakeClock(),
            ).execute(BM, NewMenuItem(brand_id=brand.id, name="X", price=Decimal("1000")))

    async def test_negative_price_is_rejected(self) -> None:
        brand = brand_of()

        with pytest.raises(DomainValidationError):
            await CreateMenuItem(
                FakeMenuRepository(),
                FakeBrandRepository([brand]),
                FakeOutletRepository(),
                FakeClock(),
            ).execute(TA, NewMenuItem(brand_id=brand.id, name="X", price=Decimal("-1")))


class TestReadMenuItems:
    async def test_sa_must_pass_tenant_id_to_list(self) -> None:
        with pytest.raises(DomainValidationError):
            await ListMenuItems(FakeMenuRepository()).execute(SA, None, MenuFilters(), 1, 20)

    async def test_list_is_scoped_to_caller_tenant(self) -> None:
        brand_a, brand_b = brand_of(), brand_of(TENANT_B, slug="lain")
        menus = FakeMenuRepository()
        clock = FakeClock()
        await CreateMenuItem(
            menus, FakeBrandRepository([brand_a]), FakeOutletRepository(), clock
        ).execute(TA, NewMenuItem(brand_id=brand_a.id, name="Punya A", price=Decimal("1000")))
        await CreateMenuItem(
            menus, FakeBrandRepository([brand_b]), FakeOutletRepository(), clock
        ).execute(TA_B, NewMenuItem(brand_id=brand_b.id, name="Punya B", price=Decimal("1000")))

        items, total = await ListMenuItems(menus).execute(TA, None, MenuFilters(), 1, 20)

        assert total == 1
        assert [i.name for i in items] == ["Punya A"]

    async def test_filters_narrow_the_result(self) -> None:
        brand = brand_of()
        outlet = outlet_of(brand)
        menus = FakeMenuRepository()
        create = CreateMenuItem(
            menus, FakeBrandRepository([brand]), FakeOutletRepository([outlet]), FakeClock()
        )
        await create.execute(
            TA,
            NewMenuItem(
                brand_id=brand.id, name="Es Kopi Susu", price=Decimal("24000"), category="Minuman"
            ),
        )
        await create.execute(
            TA,
            NewMenuItem(
                brand_id=brand.id,
                name="Nasi Goreng",
                price=Decimal("30000"),
                category="Makanan",
                is_available=False,
            ),
        )
        await create.execute(
            TA,
            NewMenuItem(
                brand_id=brand.id, outlet_id=outlet.id, name="Kopi Tubruk", price=Decimal("18000")
            ),
        )

        by_category, _ = await ListMenuItems(menus).execute(
            TA, None, MenuFilters(category="Minuman"), 1, 20
        )
        by_availability, _ = await ListMenuItems(menus).execute(
            TA, None, MenuFilters(is_available=False), 1, 20
        )
        by_outlet, _ = await ListMenuItems(menus).execute(
            TA, None, MenuFilters(outlet_id=outlet.id), 1, 20
        )
        by_search, _ = await ListMenuItems(menus).execute(
            TA, None, MenuFilters(search="kopi"), 1, 20
        )

        assert [i.name for i in by_category] == ["Es Kopi Susu"]
        assert [i.name for i in by_availability] == ["Nasi Goreng"]
        assert [i.name for i in by_outlet] == ["Kopi Tubruk"]
        assert {i.name for i in by_search} == {"Es Kopi Susu", "Kopi Tubruk"}

    async def test_get_item_of_another_tenant_is_404(self) -> None:
        brand_b = brand_of(TENANT_B, slug="lain")
        menus = FakeMenuRepository()
        item = await CreateMenuItem(
            menus, FakeBrandRepository([brand_b]), FakeOutletRepository(), FakeClock()
        ).execute(TA_B, NewMenuItem(brand_id=brand_b.id, name="Punya B", price=Decimal("1000")))

        with pytest.raises(EntityNotFound):
            await GetMenuItem(menus).execute(TA, item.id)

    async def test_sa_reads_across_tenants(self) -> None:
        brand_b = brand_of(TENANT_B, slug="lain")
        menus = FakeMenuRepository()
        item = await CreateMenuItem(
            menus, FakeBrandRepository([brand_b]), FakeOutletRepository(), FakeClock()
        ).execute(TA_B, NewMenuItem(brand_id=brand_b.id, name="Punya B", price=Decimal("1000")))

        assert (await GetMenuItem(menus).execute(SA, item.id)).id == item.id


class TestWriteMenuItems:
    async def _item(self, menus: FakeMenuRepository, brand: Brand) -> uuid.UUID:
        item = await CreateMenuItem(
            menus, FakeBrandRepository([brand]), FakeOutletRepository(), FakeClock()
        ).execute(TA, NewMenuItem(brand_id=brand.id, name="Es Kopi Susu", price=Decimal("24000")))
        return item.id

    async def test_update_changes_price_and_availability(self) -> None:
        brand = brand_of()
        menus = FakeMenuRepository()
        item_id = await self._item(menus, brand)

        updated = await UpdateMenuItem(menus, FakeClock()).execute(
            TA, item_id, MenuItemChanges(price=Decimal("26000"), is_available=False)
        )

        assert updated.price.amount == Decimal("26000")
        assert updated.is_available is False
        assert updated.updated_at == NOW

    async def test_update_sets_every_optional_field(self) -> None:
        brand = brand_of()
        menus = FakeMenuRepository()
        item_id = await self._item(menus, brand)

        updated = await UpdateMenuItem(menus, FakeClock()).execute(
            TA,
            item_id,
            MenuItemChanges(
                name="Es Kopi Aren",
                currency="sgd",
                category="Minuman",
                description="Gula aren",
                image_url="https://cdn.example/kopi.png",
            ),
        )

        assert updated.name == "Es Kopi Aren"
        assert updated.price.currency == "SGD"
        assert updated.price.amount == Decimal("24000")
        assert updated.category == "Minuman"
        assert updated.description == "Gula aren"
        assert updated.image_url == "https://cdn.example/kopi.png"

    async def test_update_rejects_invalid_price(self) -> None:
        brand = brand_of()
        menus = FakeMenuRepository()
        item_id = await self._item(menus, brand)

        with pytest.raises(DomainValidationError):
            await UpdateMenuItem(menus, FakeClock()).execute(
                TA, item_id, MenuItemChanges(price=Decimal("10.005"))
            )

    async def test_update_of_another_tenant_is_404(self) -> None:
        brand = brand_of()
        menus = FakeMenuRepository()
        item_id = await self._item(menus, brand)

        with pytest.raises(EntityNotFound):
            await UpdateMenuItem(menus, FakeClock()).execute(
                TA_B, item_id, MenuItemChanges(name="dibajak")
            )

    async def test_bm_outside_their_assignment_is_404(self) -> None:
        brand = brand_of()
        menus = FakeMenuRepository()
        item_id = await self._item(menus, brand)

        with pytest.raises(EntityNotFound):
            await UpdateMenuItem(menus, FakeClock()).execute(BM, item_id, MenuItemChanges(name="x"))

    async def test_delete_is_soft_and_hides_the_row(self) -> None:
        brand = brand_of()
        menus = FakeMenuRepository()
        item_id = await self._item(menus, brand)

        await DeleteMenuItem(menus, FakeClock()).execute(TA, item_id)

        with pytest.raises(EntityNotFound):
            await GetMenuItem(menus).execute(TA, item_id)

    async def test_bm_outside_their_assignment_cannot_delete(self) -> None:
        brand = brand_of()
        menus = FakeMenuRepository()
        item_id = await self._item(menus, brand)

        with pytest.raises(EntityNotFound):
            await DeleteMenuItem(menus, FakeClock()).execute(BM, item_id)


class TestFaqs:
    async def test_create_and_list_sorted_by_sort_order(self) -> None:
        brand = brand_of()
        faqs = FakeFaqRepository()
        create = CreateFaq(faqs, FakeBrandRepository([brand]), FakeOutletRepository(), FakeClock())
        await create.execute(
            TA, NewFaq(brand_id=brand.id, question="Kedua?", answer="B", sort_order=2)
        )
        await create.execute(
            TA, NewFaq(brand_id=brand.id, question="Pertama?", answer="A", sort_order=1)
        )

        items, total = await ListFaqs(faqs).execute(TA, None, FaqFilters(), 1, 20)

        assert total == 2
        assert [f.question for f in items] == ["Pertama?", "Kedua?"]

    async def test_list_filters_inactive(self) -> None:
        brand = brand_of()
        faqs = FakeFaqRepository()
        create = CreateFaq(faqs, FakeBrandRepository([brand]), FakeOutletRepository(), FakeClock())
        await create.execute(TA, NewFaq(brand_id=brand.id, question="Aktif?", answer="ya"))
        await create.execute(
            TA, NewFaq(brand_id=brand.id, question="Nonaktif?", answer="tidak", is_active=False)
        )

        items, _ = await ListFaqs(faqs).execute(TA, None, FaqFilters(is_active=True), 1, 20)

        assert [f.question for f in items] == ["Aktif?"]

    async def test_bm_outside_their_assignment_cannot_create(self) -> None:
        brand = brand_of()

        with pytest.raises(EntityNotFound):
            await CreateFaq(
                FakeFaqRepository(),
                FakeBrandRepository([brand]),
                FakeOutletRepository(),
                FakeClock(),
            ).execute(BM, NewFaq(brand_id=brand.id, question="q", answer="a"))

    async def test_update_and_soft_delete(self) -> None:
        brand = brand_of()
        faqs = FakeFaqRepository()
        faq = await CreateFaq(
            faqs, FakeBrandRepository([brand]), FakeOutletRepository(), FakeClock()
        ).execute(TA, NewFaq(brand_id=brand.id, question="q", answer="a"))

        updated = await UpdateFaq(faqs, FakeClock()).execute(
            TA,
            faq.id,
            FaqChanges(question="q baru", answer="a baru", is_active=False, sort_order=5),
        )
        assert updated.question == "q baru"
        assert updated.answer == "a baru"
        assert updated.is_active is False
        assert updated.sort_order == 5

        await DeleteFaq(faqs, FakeClock()).execute(TA, faq.id)
        with pytest.raises(EntityNotFound):
            await GetFaq(faqs).execute(TA, faq.id)

    async def test_scope_violation_is_404(self) -> None:
        brand_b = brand_of(TENANT_B, slug="lain")
        faqs = FakeFaqRepository()
        faq = await CreateFaq(
            faqs, FakeBrandRepository([brand_b]), FakeOutletRepository(), FakeClock()
        ).execute(TA_B, NewFaq(brand_id=brand_b.id, question="q", answer="a"))

        with pytest.raises(EntityNotFound):
            await GetFaq(faqs).execute(TA, faq.id)


class TestPromotions:
    def _new(self, brand: Brand, **kw: object) -> NewPromotion:
        base: dict[str, object] = {
            "brand_id": brand.id,
            "title": "Diskon Jumat",
            "description": "Diskon 20%",
            "starts_at": datetime(2026, 7, 1, tzinfo=UTC),
            "ends_at": datetime(2026, 8, 1, tzinfo=UTC),
        }
        base.update(kw)
        return NewPromotion(**base)  # type: ignore[arg-type]

    async def test_create_promo(self) -> None:
        brand = brand_of()
        promos = FakePromotionRepository()

        promo = await CreatePromotion(
            promos, FakeBrandRepository([brand]), FakeOutletRepository(), FakeClock()
        ).execute(TA, self._new(brand))

        assert promo.tenant_id == TENANT_A
        assert promo.is_running_at(NOW) is True

    async def test_starts_after_ends_is_rejected(self) -> None:
        brand = brand_of()

        with pytest.raises(DomainValidationError):
            await CreatePromotion(
                FakePromotionRepository(),
                FakeBrandRepository([brand]),
                FakeOutletRepository(),
                FakeClock(),
            ).execute(
                TA,
                self._new(
                    brand,
                    starts_at=datetime(2026, 8, 1, tzinfo=UTC),
                    ends_at=datetime(2026, 7, 1, tzinfo=UTC),
                ),
            )

    async def test_naive_datetime_is_rejected(self) -> None:
        brand = brand_of()

        with pytest.raises(DomainValidationError):
            await CreatePromotion(
                FakePromotionRepository(),
                FakeBrandRepository([brand]),
                FakeOutletRepository(),
                FakeClock(),
            ).execute(TA, self._new(brand, starts_at=datetime(2026, 7, 1)))  # noqa: DTZ001

    async def test_active_filter_uses_the_clock(self) -> None:
        brand = brand_of()
        promos = FakePromotionRepository()
        create = CreatePromotion(
            promos, FakeBrandRepository([brand]), FakeOutletRepository(), FakeClock()
        )
        await create.execute(TA, self._new(brand, title="Berjalan"))
        await create.execute(
            TA,
            self._new(
                brand,
                title="Sudah lewat",
                starts_at=datetime(2026, 1, 1, tzinfo=UTC),
                ends_at=datetime(2026, 2, 1, tzinfo=UTC),
            ),
        )
        await create.execute(
            TA,
            self._new(
                brand,
                title="Belum mulai",
                starts_at=datetime(2026, 12, 1, tzinfo=UTC),
                ends_at=None,
            ),
        )

        running, total = await ListPromotions(promos, FakeClock()).execute(
            TA, None, PromotionFilters(active=True), 1, 20
        )
        everything, all_total = await ListPromotions(promos, FakeClock()).execute(
            TA, None, PromotionFilters(), 1, 20
        )

        assert [p.title for p in running] == ["Berjalan"]
        assert total == 1
        assert all_total == 3
        assert len(everything) == 3

    async def test_update_rejects_window_inversion(self) -> None:
        brand = brand_of()
        promos = FakePromotionRepository()
        promo = await CreatePromotion(
            promos, FakeBrandRepository([brand]), FakeOutletRepository(), FakeClock()
        ).execute(TA, self._new(brand))

        with pytest.raises(DomainValidationError):
            await UpdatePromotion(promos, FakeClock()).execute(
                TA, promo.id, PromotionChanges(ends_at=datetime(2026, 6, 1, tzinfo=UTC))
            )

    async def test_update_sets_every_optional_field(self) -> None:
        brand = brand_of()
        promos = FakePromotionRepository()
        promo = await CreatePromotion(
            promos, FakeBrandRepository([brand]), FakeOutletRepository(), FakeClock()
        ).execute(TA, self._new(brand))

        updated = await UpdatePromotion(promos, FakeClock()).execute(
            TA,
            promo.id,
            PromotionChanges(
                title="Diskon Sabtu",
                description="Diskon 25%",
                starts_at=datetime(2026, 7, 5, tzinfo=UTC),
                terms="Maksimal 1x per pelanggan",
            ),
        )

        assert updated.title == "Diskon Sabtu"
        assert updated.description == "Diskon 25%"
        assert updated.starts_at == datetime(2026, 7, 5, tzinfo=UTC)
        assert updated.terms == "Maksimal 1x per pelanggan"

    async def test_bm_outside_assignment_and_scope_violation_are_both_404(self) -> None:
        brand = brand_of()
        brand_b = brand_of(TENANT_B, slug="lain")
        promos = FakePromotionRepository()

        with pytest.raises(EntityNotFound):
            await CreatePromotion(
                promos, FakeBrandRepository([brand]), FakeOutletRepository(), FakeClock()
            ).execute(BM, self._new(brand))

        foreign = await CreatePromotion(
            promos, FakeBrandRepository([brand_b]), FakeOutletRepository(), FakeClock()
        ).execute(TA_B, self._new(brand_b))

        with pytest.raises(EntityNotFound):
            await GetPromotion(promos).execute(TA, foreign.id)

    async def test_soft_delete(self) -> None:
        brand = brand_of()
        promos = FakePromotionRepository()
        promo = await CreatePromotion(
            promos, FakeBrandRepository([brand]), FakeOutletRepository(), FakeClock()
        ).execute(TA, self._new(brand))

        await DeletePromotion(promos, FakeClock()).execute(TA, promo.id)

        with pytest.raises(EntityNotFound):
            await GetPromotion(promos).execute(TA, promo.id)
