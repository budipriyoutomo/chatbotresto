"""E2-S1/S2/S3: tenant/brand/outlet CRUD use cases — permission, scope (404), validation."""

import uuid

import pytest

from app.application.context import RequestContext
from app.application.use_cases.organization.brands import (
    BrandChanges,
    CreateBrand,
    DeleteBrand,
    GetBrand,
    ListBrands,
    NewBrand,
    UpdateBrand,
)
from app.application.use_cases.organization.outlets import (
    CreateOutlet,
    DeleteOutlet,
    GetOutlet,
    ListOutlets,
    NewOutlet,
    OutletChanges,
    UpdateOutlet,
)
from app.application.use_cases.organization.tenants import (
    CreateTenant,
    DeleteTenant,
    GetTenant,
    ListTenants,
    NewTenant,
    TenantChanges,
    UpdateTenant,
)
from app.domain.entities.brand import Brand
from app.domain.entities.outlet import Outlet
from app.domain.entities.tenant import Tenant
from app.domain.errors import (
    DomainValidationError,
    EntityNotFound,
    PermissionDenied,
    ResourceConflict,
    ScopeViolation,
)
from app.domain.value_objects.role import Role
from tests.fakes import (
    FakeBrandRepository,
    FakeClock,
    FakeOutletRepository,
    FakeTenantRepository,
)

TENANT_A = uuid.uuid4()
TENANT_B = uuid.uuid4()

SA = RequestContext(user_id=uuid.uuid4(), role=Role.SUPER_ADMIN, tenant_id=None)
TA = RequestContext(user_id=uuid.uuid4(), role=Role.TENANT_ADMIN, tenant_id=TENANT_A)
BM = RequestContext(user_id=uuid.uuid4(), role=Role.BRAND_MANAGER, tenant_id=TENANT_A)


def tenant_a() -> Tenant:
    return Tenant(id=TENANT_A, name="Grup A", slug="grup-a")


class TestTenants:
    async def test_sa_creates_tenant(self) -> None:
        repo = FakeTenantRepository()
        out = await CreateTenant(repo, FakeClock()).execute(SA, NewTenant(name="Grup", slug="grup"))
        assert out.slug == "grup"
        assert out.created_at is not None

    async def test_ta_cannot_create_tenant(self) -> None:
        with pytest.raises(PermissionDenied):
            await CreateTenant(FakeTenantRepository(), FakeClock()).execute(
                TA, NewTenant(name="X", slug="x")
            )

    async def test_duplicate_slug_conflicts(self) -> None:
        repo = FakeTenantRepository([tenant_a()])
        with pytest.raises(ResourceConflict):
            await CreateTenant(repo, FakeClock()).execute(SA, NewTenant(name="Dup", slug="grup-a"))

    async def test_invalid_slug_rejected(self) -> None:
        with pytest.raises(DomainValidationError):
            await CreateTenant(FakeTenantRepository(), FakeClock()).execute(
                SA, NewTenant(name="Bad", slug="Bad Slug")
            )

    async def test_ta_gets_own_tenant(self) -> None:
        repo = FakeTenantRepository([tenant_a()])
        out = await GetTenant(repo).execute(TA, TENANT_A)
        assert out.id == TENANT_A

    async def test_ta_getting_other_tenant_is_404_scope(self) -> None:
        repo = FakeTenantRepository([tenant_a()])
        with pytest.raises(ScopeViolation):
            await GetTenant(repo).execute(TA, TENANT_B)

    async def test_bm_cannot_read_tenant(self) -> None:
        repo = FakeTenantRepository([tenant_a()])
        with pytest.raises(PermissionDenied):
            await GetTenant(repo).execute(BM, TENANT_A)

    async def test_missing_tenant_is_not_found(self) -> None:
        with pytest.raises(EntityNotFound):
            await GetTenant(FakeTenantRepository()).execute(SA, TENANT_A)

    async def test_ta_cannot_change_status(self) -> None:
        repo = FakeTenantRepository([tenant_a()])
        with pytest.raises(PermissionDenied):
            await UpdateTenant(repo, FakeClock()).execute(
                TA, TENANT_A, TenantChanges(status="suspended")
            )

    async def test_ta_updates_own_name(self) -> None:
        repo = FakeTenantRepository([tenant_a()])
        out = await UpdateTenant(repo, FakeClock()).execute(
            TA, TENANT_A, TenantChanges(name="Baru")
        )
        assert out.name == "Baru"

    async def test_sa_soft_deletes_tenant(self) -> None:
        repo = FakeTenantRepository([tenant_a()])
        await DeleteTenant(repo, FakeClock()).execute(SA, TENANT_A)
        assert await repo.get(TENANT_A) is None

    async def test_ta_cannot_delete_tenant(self) -> None:
        repo = FakeTenantRepository([tenant_a()])
        with pytest.raises(PermissionDenied):
            await DeleteTenant(repo, FakeClock()).execute(TA, TENANT_A)

    async def test_ta_cannot_list_tenants(self) -> None:
        with pytest.raises(PermissionDenied):
            await ListTenants(FakeTenantRepository()).execute(TA, page=1, per_page=20)

    async def test_sa_lists_tenants(self) -> None:
        repo = FakeTenantRepository([tenant_a()])
        items, total = await ListTenants(repo).execute(SA, page=1, per_page=20)
        assert total == 1 and len(items) == 1


class TestBrands:
    def _create(self, brands: FakeBrandRepository, tenants: FakeTenantRepository) -> CreateBrand:
        return CreateBrand(brands, tenants, FakeClock())

    async def test_ta_creates_brand_in_own_tenant(self) -> None:
        brands = FakeBrandRepository()
        tenants = FakeTenantRepository([tenant_a()])
        out = await self._create(brands, tenants).execute(
            TA, NewBrand(tenant_id=TENANT_A, name="Kopi", slug="kopi")
        )
        assert out.tenant_id == TENANT_A

    async def test_ta_cannot_create_brand_in_other_tenant(self) -> None:
        with pytest.raises(ScopeViolation):
            await self._create(FakeBrandRepository(), FakeTenantRepository([tenant_a()])).execute(
                TA, NewBrand(tenant_id=TENANT_B, name="X", slug="x")
            )

    async def test_bm_cannot_create_brand(self) -> None:
        with pytest.raises(PermissionDenied):
            await self._create(FakeBrandRepository(), FakeTenantRepository([tenant_a()])).execute(
                BM, NewBrand(tenant_id=TENANT_A, name="X", slug="x")
            )

    async def test_sa_create_brand_for_missing_tenant_is_404(self) -> None:
        with pytest.raises(EntityNotFound):
            await self._create(FakeBrandRepository(), FakeTenantRepository()).execute(
                SA, NewBrand(tenant_id=TENANT_A, name="X", slug="x")
            )

    async def test_duplicate_brand_slug_per_tenant_conflicts(self) -> None:
        existing = Brand(id=uuid.uuid4(), tenant_id=TENANT_A, name="Kopi", slug="kopi")
        brands = FakeBrandRepository([existing])
        with pytest.raises(ResourceConflict):
            await self._create(brands, FakeTenantRepository([tenant_a()])).execute(
                TA, NewBrand(tenant_id=TENANT_A, name="Kopi2", slug="kopi")
            )

    async def test_ta_getting_brand_in_other_tenant_is_404(self) -> None:
        other = Brand(id=uuid.uuid4(), tenant_id=TENANT_B, name="Lain", slug="lain")
        brands = FakeBrandRepository([other])
        with pytest.raises(EntityNotFound):
            await GetBrand(brands).execute(TA, other.id)

    async def test_sa_gets_brand_cross_tenant(self) -> None:
        other = Brand(id=uuid.uuid4(), tenant_id=TENANT_B, name="Lain", slug="lain")
        brands = FakeBrandRepository([other])
        out = await GetBrand(brands).execute(SA, other.id)
        assert out.id == other.id

    async def test_ta_lists_own_brands(self) -> None:
        brands = FakeBrandRepository(
            [Brand(id=uuid.uuid4(), tenant_id=TENANT_A, name="K", slug="k")]
        )
        items, total = await ListBrands(brands).execute(TA, None, page=1, per_page=20)
        assert total == 1

    async def test_sa_list_brands_requires_tenant_id(self) -> None:
        with pytest.raises(DomainValidationError):
            await ListBrands(FakeBrandRepository()).execute(SA, None, page=1, per_page=20)

    async def test_ta_updates_brand(self) -> None:
        brand = Brand(id=uuid.uuid4(), tenant_id=TENANT_A, name="K", slug="k")
        brands = FakeBrandRepository([brand])
        out = await UpdateBrand(brands, FakeClock()).execute(
            TA, brand.id, BrandChanges(name="Kopi Baru")
        )
        assert out.name == "Kopi Baru"

    async def test_ta_soft_deletes_brand(self) -> None:
        brand = Brand(id=uuid.uuid4(), tenant_id=TENANT_A, name="K", slug="k")
        brands = FakeBrandRepository([brand])
        await DeleteBrand(brands, FakeClock()).execute(TA, brand.id)
        assert await brands.get(TENANT_A, brand.id) is None


class TestOutlets:
    def _create(self, outlets: FakeOutletRepository, brands: FakeBrandRepository) -> CreateOutlet:
        return CreateOutlet(outlets, brands, FakeClock())

    def _brand(self) -> Brand:
        return Brand(id=uuid.uuid4(), tenant_id=TENANT_A, name="Kopi", slug="kopi")

    async def test_ta_creates_outlet_deriving_tenant_from_brand(self) -> None:
        brand = self._brand()
        outlets = FakeOutletRepository()
        out = await self._create(outlets, FakeBrandRepository([brand])).execute(
            TA, NewOutlet(brand_id=brand.id, name="Sudirman", slug="sudirman")
        )
        assert out.tenant_id == TENANT_A
        assert out.brand_id == brand.id
        assert out.timezone == "Asia/Jakarta"

    async def test_create_outlet_in_unscoped_brand_is_404(self) -> None:
        other_brand = Brand(id=uuid.uuid4(), tenant_id=TENANT_B, name="Lain", slug="lain")
        with pytest.raises(EntityNotFound):
            await self._create(FakeOutletRepository(), FakeBrandRepository([other_brand])).execute(
                TA, NewOutlet(brand_id=other_brand.id, name="X", slug="x")
            )

    async def test_invalid_timezone_rejected(self) -> None:
        brand = self._brand()
        with pytest.raises(DomainValidationError):
            await self._create(FakeOutletRepository(), FakeBrandRepository([brand])).execute(
                TA, NewOutlet(brand_id=brand.id, name="X", slug="x", timezone="Mars/Base")
            )

    async def test_invalid_opening_hours_rejected(self) -> None:
        brand = self._brand()
        with pytest.raises(DomainValidationError):
            await self._create(FakeOutletRepository(), FakeBrandRepository([brand])).execute(
                TA,
                NewOutlet(
                    brand_id=brand.id,
                    name="X",
                    slug="x",
                    opening_hours={"mon": [{"open": "22:00", "close": "09:00"}]},
                ),
            )

    async def test_duplicate_outlet_slug_per_brand_conflicts(self) -> None:
        brand = self._brand()
        existing = Outlet(
            id=uuid.uuid4(), tenant_id=TENANT_A, brand_id=brand.id, name="S", slug="sudirman"
        )
        with pytest.raises(ResourceConflict):
            await self._create(
                FakeOutletRepository([existing]), FakeBrandRepository([brand])
            ).execute(TA, NewOutlet(brand_id=brand.id, name="S2", slug="sudirman"))

    async def test_ta_updates_outlet_hours(self) -> None:
        brand = self._brand()
        outlet = Outlet(id=uuid.uuid4(), tenant_id=TENANT_A, brand_id=brand.id, name="S", slug="s")
        outlets = FakeOutletRepository([outlet])
        out = await UpdateOutlet(outlets, FakeClock()).execute(
            TA,
            outlet.id,
            OutletChanges(opening_hours={"mon": [{"open": "08:00", "close": "17:00"}]}),
        )
        assert out.opening_hours == {"mon": [{"open": "08:00", "close": "17:00"}]}

    async def test_ta_gets_outlet_in_other_tenant_is_404(self) -> None:
        outlet = Outlet(
            id=uuid.uuid4(), tenant_id=TENANT_B, brand_id=uuid.uuid4(), name="S", slug="s"
        )
        with pytest.raises(EntityNotFound):
            await GetOutlet(FakeOutletRepository([outlet])).execute(TA, outlet.id)

    async def test_bm_cannot_create_outlet(self) -> None:
        brand = self._brand()
        with pytest.raises(PermissionDenied):
            await self._create(FakeOutletRepository(), FakeBrandRepository([brand])).execute(
                BM, NewOutlet(brand_id=brand.id, name="X", slug="x")
            )

    async def test_sa_gets_outlet_cross_tenant(self) -> None:
        outlet = Outlet(
            id=uuid.uuid4(), tenant_id=TENANT_B, brand_id=uuid.uuid4(), name="S", slug="s"
        )
        out = await GetOutlet(FakeOutletRepository([outlet])).execute(SA, outlet.id)
        assert out.id == outlet.id

    async def test_sa_list_outlets_requires_tenant_id(self) -> None:
        with pytest.raises(DomainValidationError):
            await ListOutlets(FakeOutletRepository()).execute(SA, None, None, 1, 20)

    async def test_ta_lists_outlets_filtered_by_brand(self) -> None:
        brand = self._brand()
        outlet = Outlet(id=uuid.uuid4(), tenant_id=TENANT_A, brand_id=brand.id, name="S", slug="s")
        outlets = FakeOutletRepository([outlet])
        items, total = await ListOutlets(outlets).execute(TA, None, brand.id, 1, 20)
        assert total == 1

    async def test_update_outlet_duplicate_slug_conflicts(self) -> None:
        brand = self._brand()
        target = Outlet(id=uuid.uuid4(), tenant_id=TENANT_A, brand_id=brand.id, name="A", slug="a")
        other = Outlet(
            id=uuid.uuid4(), tenant_id=TENANT_A, brand_id=brand.id, name="B", slug="taken"
        )
        outlets = FakeOutletRepository([target, other])
        with pytest.raises(ResourceConflict):
            await UpdateOutlet(outlets, FakeClock()).execute(
                TA, target.id, OutletChanges(slug="taken")
            )

    async def test_update_outlet_invalid_status_rejected(self) -> None:
        brand = self._brand()
        outlet = Outlet(id=uuid.uuid4(), tenant_id=TENANT_A, brand_id=brand.id, name="S", slug="s")
        with pytest.raises(DomainValidationError):
            await UpdateOutlet(FakeOutletRepository([outlet]), FakeClock()).execute(
                TA, outlet.id, OutletChanges(status="bogus")
            )

    async def test_update_outlet_fields(self) -> None:
        brand = self._brand()
        outlet = Outlet(id=uuid.uuid4(), tenant_id=TENANT_A, brand_id=brand.id, name="S", slug="s")
        out = await UpdateOutlet(FakeOutletRepository([outlet]), FakeClock()).execute(
            TA,
            outlet.id,
            OutletChanges(name="Baru", address="Jl. Baru", city="Jakarta", phone="0210001"),
        )
        assert out.name == "Baru"
        assert out.city == "Jakarta"

    async def test_bm_cannot_delete_outlet(self) -> None:
        brand = self._brand()
        outlet = Outlet(id=uuid.uuid4(), tenant_id=TENANT_A, brand_id=brand.id, name="S", slug="s")
        with pytest.raises(PermissionDenied):
            await DeleteOutlet(FakeOutletRepository([outlet]), FakeClock()).execute(BM, outlet.id)

    async def test_ta_soft_deletes_outlet(self) -> None:
        brand = self._brand()
        outlet = Outlet(id=uuid.uuid4(), tenant_id=TENANT_A, brand_id=brand.id, name="S", slug="s")
        outlets = FakeOutletRepository([outlet])
        await DeleteOutlet(outlets, FakeClock()).execute(TA, outlet.id)
        assert await outlets.get(TENANT_A, outlet.id) is None
