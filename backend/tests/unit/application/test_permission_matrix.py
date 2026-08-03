"""E2-S5 + E3-S4: matriks permission 4 peran (15 §2) — exit criterion Sprint 5.

Dua tahap penegakan (15 §3), dan bedanya penting:

* **permission** — bolehkah peran ini melakukan *jenis* aksi ini sama sekali → `PermissionDenied`
  (403);
* **scope** — apakah baris ini ada di dalam tenant/brand/outlet yang di-assign ke pemanggil →
  `EntityNotFound` (404), **bukan** 403, karena 403 sudah membuktikan barisnya ada (07 §1).

Fokus berkas ini adalah baris "BM" dan "OM" di tabel 15 §2 yang sebelumnya cuma ditolak 403
tanpa penyaringan per-assignment.
"""

from __future__ import annotations

import uuid
from decimal import Decimal

import pytest

from app.application.context import RequestContext
from app.application.use_cases.catalog.menus import (
    CreateMenuItem,
    DeleteMenuItem,
    MenuItemChanges,
    NewMenuItem,
    UpdateMenuItem,
)
from app.application.use_cases.organization.brands import GetBrand, ListBrands
from app.application.use_cases.organization.outlets import (
    GetOutlet,
    ListOutlets,
    OutletChanges,
    UpdateOutlet,
)
from app.domain.entities.brand import Brand
from app.domain.entities.menu_item import MenuItem
from app.domain.entities.outlet import Outlet
from app.domain.errors import EntityNotFound, PermissionDenied
from app.domain.value_objects.money import Money
from app.domain.value_objects.role import Role
from tests.fakes import (
    FakeBrandRepository,
    FakeClock,
    FakeMenuRepository,
    FakeOutletRepository,
)

TENANT = uuid.uuid4()

BRAND_MINE = Brand(id=uuid.uuid4(), tenant_id=TENANT, name="Kopi", slug="kopi")
BRAND_OTHER = Brand(id=uuid.uuid4(), tenant_id=TENANT, name="Teh", slug="teh")
OUTLET_MINE = Outlet(
    id=uuid.uuid4(), tenant_id=TENANT, brand_id=BRAND_MINE.id, name="Sudirman", slug="sudirman"
)
OUTLET_OTHER = Outlet(
    id=uuid.uuid4(), tenant_id=TENANT, brand_id=BRAND_MINE.id, name="Thamrin", slug="thamrin"
)


def ctx(role: Role, *, brands: set[uuid.UUID] | None = None, outlets: set[uuid.UUID] | None = None):
    return RequestContext(
        user_id=uuid.uuid4(),
        role=role,
        tenant_id=None if role is Role.SUPER_ADMIN else TENANT,
        brand_ids=frozenset(brands or set()),
        outlet_ids=frozenset(outlets or set()),
    )


BM = ctx(Role.BRAND_MANAGER, brands={BRAND_MINE.id})
OM = ctx(Role.OUTLET_MANAGER, outlets={OUTLET_MINE.id})
TA = ctx(Role.TENANT_ADMIN)


def _menu(outlet_id: uuid.UUID | None, brand_id: uuid.UUID = BRAND_MINE.id) -> MenuItem:
    return MenuItem(
        id=uuid.uuid4(),
        tenant_id=TENANT,
        brand_id=brand_id,
        outlet_id=outlet_id,
        name="Es Kopi Susu",
        price=Money(Decimal("24000.00")),
    )


def _repos(items: list[MenuItem] | None = None):
    return (
        FakeMenuRepository(items or []),
        FakeBrandRepository([BRAND_MINE, BRAND_OTHER]),
        FakeOutletRepository([OUTLET_MINE, OUTLET_OTHER]),
    )


def _create(menus, brands, outlets) -> CreateMenuItem:
    return CreateMenuItem(menus, brands, outlets, FakeClock())


def _update(menus, brands, outlets) -> UpdateMenuItem:
    return UpdateMenuItem(menus, FakeClock())


def _new(outlet_id: uuid.UUID | None, brand_id: uuid.UUID = BRAND_MINE.id) -> NewMenuItem:
    return NewMenuItem(
        brand_id=brand_id, outlet_id=outlet_id, name="Baru", price=Decimal("1000.00")
    )


class TestBrandLevelRowsAreBrandLevelAuthority:
    """15 §2: baris brand (`outlet_id NULL`) adalah definisi bersama semua outlet."""

    async def test_outlet_manager_cannot_write_a_brand_level_row(self) -> None:
        menus, brands, outlets = _repos()

        with pytest.raises(PermissionDenied):
            await _create(menus, brands, outlets).execute(OM, _new(outlet_id=None))

    async def test_brand_manager_writes_a_brand_level_row_of_their_own_brand(self) -> None:
        menus, brands, outlets = _repos()

        created = await _create(menus, brands, outlets).execute(BM, _new(outlet_id=None))

        assert created.outlet_id is None
        assert created.brand_id == BRAND_MINE.id

    async def test_brand_manager_cannot_write_into_a_brand_they_do_not_hold(self) -> None:
        """Di luar assignment → 404, bukan 403: keberadaan brand lain tak boleh terkonfirmasi."""
        menus, brands, outlets = _repos()

        with pytest.raises(EntityNotFound):
            await _create(menus, brands, outlets).execute(
                BM, _new(outlet_id=None, brand_id=BRAND_OTHER.id)
            )

    async def test_tenant_admin_writes_any_brand_in_their_tenant(self) -> None:
        menus, brands, outlets = _repos()

        created = await _create(menus, brands, outlets).execute(
            TA, _new(outlet_id=None, brand_id=BRAND_OTHER.id)
        )

        assert created.brand_id == BRAND_OTHER.id


class TestOutletRowsAreLocalAuthority:
    """E3-S4: OM boleh CRUD katalog outlet-nya sendiri, dan hanya itu."""

    async def test_outlet_manager_creates_a_row_for_their_own_outlet(self) -> None:
        menus, brands, outlets = _repos()

        created = await _create(menus, brands, outlets).execute(OM, _new(outlet_id=OUTLET_MINE.id))

        assert created.outlet_id == OUTLET_MINE.id

    async def test_outlet_manager_cannot_create_a_row_for_another_outlet(self) -> None:
        menus, brands, outlets = _repos()

        with pytest.raises(EntityNotFound):
            await _create(menus, brands, outlets).execute(OM, _new(outlet_id=OUTLET_OTHER.id))

    async def test_outlet_manager_can_update_their_own_outlet_row(self) -> None:
        item = _menu(outlet_id=OUTLET_MINE.id)
        menus, brands, outlets = _repos([item])

        updated = await _update(menus, brands, outlets).execute(
            OM, item.id, MenuItemChanges(name="Nama Lokal")
        )

        assert updated.name == "Nama Lokal"

    async def test_outlet_manager_cannot_update_another_outlets_row(self) -> None:
        item = _menu(outlet_id=OUTLET_OTHER.id)
        menus, brands, outlets = _repos([item])

        with pytest.raises(EntityNotFound):
            await _update(menus, brands, outlets).execute(
                OM, item.id, MenuItemChanges(name="dibajak")
            )

    async def test_outlet_manager_cannot_update_a_brand_level_row(self) -> None:
        item = _menu(outlet_id=None)
        menus, brands, outlets = _repos([item])

        with pytest.raises(PermissionDenied):
            await _update(menus, brands, outlets).execute(
                OM, item.id, MenuItemChanges(name="dibajak")
            )

    async def test_outlet_manager_cannot_delete_a_brand_level_row(self) -> None:
        item = _menu(outlet_id=None)
        menus, brands, outlets = _repos([item])

        with pytest.raises(PermissionDenied):
            await DeleteMenuItem(menus, FakeClock()).execute(OM, item.id)

    async def test_outlet_manager_deletes_only_their_own_outlet_row(self) -> None:
        mine, theirs = _menu(OUTLET_MINE.id), _menu(OUTLET_OTHER.id)
        menus, brands, outlets = _repos([mine, theirs])

        await DeleteMenuItem(menus, FakeClock()).execute(OM, mine.id)
        with pytest.raises(EntityNotFound):
            await DeleteMenuItem(menus, FakeClock()).execute(OM, theirs.id)

    async def test_brand_manager_reaches_outlet_rows_of_their_own_brand(self) -> None:
        item = _menu(outlet_id=OUTLET_MINE.id)
        menus, brands, outlets = _repos([item])

        updated = await _update(menus, brands, outlets).execute(
            BM, item.id, MenuItemChanges(name="Diseragamkan")
        )

        assert updated.name == "Diseragamkan"

    async def test_brand_manager_cannot_reach_outlet_rows_of_another_brand(self) -> None:
        item = _menu(outlet_id=OUTLET_MINE.id, brand_id=BRAND_OTHER.id)
        menus, brands, outlets = _repos([item])

        with pytest.raises(EntityNotFound):
            await _update(menus, brands, outlets).execute(
                BM, item.id, MenuItemChanges(name="dibajak")
            )


class TestBrandReadsFollowTheAssignment:
    """15 §2: BM baca brand-nya saja (R*); OM tak punya akses brand sama sekali."""

    async def test_brand_manager_lists_only_their_own_brands(self) -> None:
        brands = FakeBrandRepository([BRAND_MINE, BRAND_OTHER])

        rows, total = await ListBrands(brands).execute(BM, None, page=1, per_page=20)

        assert [b.id for b in rows] == [BRAND_MINE.id]
        assert total == 1

    async def test_a_brand_manager_with_no_assignment_sees_nothing_not_everything(self) -> None:
        """Kosong dan "tanpa penyaringan" tidak boleh tertukar — itu jarak antara nol dan semua."""
        brands = FakeBrandRepository([BRAND_MINE, BRAND_OTHER])
        unassigned = ctx(Role.BRAND_MANAGER)

        rows, total = await ListBrands(brands).execute(unassigned, None, page=1, per_page=20)

        assert (rows, total) == ([], 0)

    async def test_brand_manager_reading_a_brand_they_do_not_hold_is_404(self) -> None:
        brands = FakeBrandRepository([BRAND_MINE, BRAND_OTHER])

        assert (await GetBrand(brands).execute(BM, BRAND_MINE.id)).id == BRAND_MINE.id
        with pytest.raises(EntityNotFound):
            await GetBrand(brands).execute(BM, BRAND_OTHER.id)

    async def test_outlet_manager_has_no_brand_access_at_all(self) -> None:
        brands = FakeBrandRepository([BRAND_MINE])

        with pytest.raises(PermissionDenied):
            await ListBrands(brands).execute(OM, None, page=1, per_page=20)
        with pytest.raises(PermissionDenied):
            await GetBrand(brands).execute(OM, BRAND_MINE.id)

    async def test_tenant_admin_still_sees_every_brand(self) -> None:
        brands = FakeBrandRepository([BRAND_MINE, BRAND_OTHER])

        _, total = await ListBrands(brands).execute(TA, None, page=1, per_page=20)

        assert total == 2


class TestOutletReadsFollowTheAssignment:
    async def test_outlet_manager_lists_only_their_own_outlets(self) -> None:
        outlets = FakeOutletRepository([OUTLET_MINE, OUTLET_OTHER])

        rows, total = await ListOutlets(outlets).execute(OM, None, None, page=1, per_page=20)

        assert [o.id for o in rows] == [OUTLET_MINE.id]
        assert total == 1

    async def test_brand_manager_lists_the_outlets_of_their_brands(self) -> None:
        outlets = FakeOutletRepository([OUTLET_MINE, OUTLET_OTHER])

        _, total = await ListOutlets(outlets).execute(BM, None, None, page=1, per_page=20)

        assert total == 2  # both belong to BRAND_MINE

    async def test_reading_an_outlet_outside_the_assignment_is_404(self) -> None:
        outlets = FakeOutletRepository([OUTLET_MINE, OUTLET_OTHER])

        assert (await GetOutlet(outlets).execute(OM, OUTLET_MINE.id)).id == OUTLET_MINE.id
        with pytest.raises(EntityNotFound):
            await GetOutlet(outlets).execute(OM, OUTLET_OTHER.id)


class TestOutletManagerUpdatesAreNarrow:
    """15 §2: OM boleh "U terbatas" — jam buka & telepon outlet-nya, tidak lebih."""

    async def test_opening_hours_and_phone_are_allowed(self) -> None:
        outlets = FakeOutletRepository([OUTLET_MINE, OUTLET_OTHER])

        updated = await UpdateOutlet(outlets, FakeClock()).execute(
            OM, OUTLET_MINE.id, OutletChanges(phone="628123", opening_hours={})
        )

        assert updated.phone == "628123"

    @pytest.mark.parametrize(
        "changes",
        [
            OutletChanges(name="Nama Baru"),
            OutletChanges(slug="slug-baru"),
            OutletChanges(status="suspended"),
            OutletChanges(timezone="Asia/Makassar"),
            OutletChanges(address="Jl. Lain"),
        ],
    )
    async def test_everything_else_is_403(self, changes: OutletChanges) -> None:
        outlets = FakeOutletRepository([OUTLET_MINE])

        with pytest.raises(PermissionDenied):
            await UpdateOutlet(outlets, FakeClock()).execute(OM, OUTLET_MINE.id, changes)

    async def test_an_outlet_manager_cannot_edit_an_outlet_they_do_not_hold(self) -> None:
        outlets = FakeOutletRepository([OUTLET_MINE, OUTLET_OTHER])

        with pytest.raises(EntityNotFound):
            await UpdateOutlet(outlets, FakeClock()).execute(
                OM, OUTLET_OTHER.id, OutletChanges(phone="628999")
            )

    async def test_a_brand_manager_still_cannot_edit_outlets(self) -> None:
        """Matriks memberi BM R* atas outlet, bukan U."""
        outlets = FakeOutletRepository([OUTLET_MINE])

        with pytest.raises(PermissionDenied):
            await UpdateOutlet(outlets, FakeClock()).execute(
                BM, OUTLET_MINE.id, OutletChanges(phone="628999")
            )
