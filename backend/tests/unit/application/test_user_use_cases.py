"""E2-S4: CRUD user tenant + assignment BM/OM (15 §1, 07 §4 catatan users)."""

from __future__ import annotations

import uuid

import pytest

from app.application.context import RequestContext
from app.application.use_cases.identity.users import (
    MIN_PASSWORD_LENGTH,
    CreateUser,
    DeleteUser,
    GetUser,
    ListUsers,
    NewUser,
    UpdateUser,
    UserChanges,
)
from app.domain.entities.brand import Brand
from app.domain.entities.outlet import Outlet
from app.domain.entities.user import User
from app.domain.errors import (
    DomainValidationError,
    EntityNotFound,
    PermissionDenied,
    ResourceConflict,
)
from app.domain.value_objects.role import Role
from tests.fakes import (
    FakeBrandRepository,
    FakeClock,
    FakeHasher,
    FakeOutletRepository,
    FakeUserRepository,
)

TENANT_A = uuid.uuid4()
TENANT_B = uuid.uuid4()

BRAND_A = Brand(id=uuid.uuid4(), tenant_id=TENANT_A, name="Kopi A", slug="kopi-a")
BRAND_B = Brand(id=uuid.uuid4(), tenant_id=TENANT_B, name="Kopi B", slug="kopi-b")
OUTLET_A = Outlet(
    id=uuid.uuid4(), tenant_id=TENANT_A, brand_id=BRAND_A.id, name="Sudirman", slug="sudirman"
)
OUTLET_B = Outlet(
    id=uuid.uuid4(), tenant_id=TENANT_B, brand_id=BRAND_B.id, name="Thamrin", slug="thamrin"
)

GOOD_PASSWORD = "kata-sandi-panjang"


def ctx(role: Role = Role.TENANT_ADMIN, tenant_id: uuid.UUID | None = TENANT_A) -> RequestContext:
    return RequestContext(
        user_id=uuid.uuid4(),
        role=role,
        tenant_id=None if role is Role.SUPER_ADMIN else tenant_id,
    )


def new_user(**kw: object) -> NewUser:
    defaults: dict[str, object] = {
        "email": "staff@a.io",
        "password": GOOD_PASSWORD,
        "full_name": "Staff A",
        "role": Role.OUTLET_MANAGER,
        "outlet_ids": frozenset({OUTLET_A.id}),
    }
    defaults.update(kw)
    return NewUser(**defaults)  # type: ignore[arg-type]


def repos(
    users: list[User] | None = None,
) -> tuple[FakeUserRepository, FakeBrandRepository, FakeOutletRepository]:
    return (
        FakeUserRepository(users),
        FakeBrandRepository([BRAND_A, BRAND_B]),
        FakeOutletRepository([OUTLET_A, OUTLET_B]),
    )


def creator(
    users: FakeUserRepository, brands: FakeBrandRepository, outlets: FakeOutletRepository
) -> CreateUser:
    return CreateUser(users, brands, outlets, FakeHasher(), FakeClock())


class TestCreateUser:
    async def test_tenant_admin_creates_a_user_in_their_own_tenant(self) -> None:
        users, brands, outlets = repos()

        created = await creator(users, brands, outlets).execute(ctx(), new_user())

        assert created.tenant_id == TENANT_A
        assert created.role is Role.OUTLET_MANAGER
        assert created.password_hash != GOOD_PASSWORD  # never stored in the clear
        assert users.outlet_assignments[created.id] == {OUTLET_A.id}

    async def test_a_role_that_cannot_manage_users_is_403(self) -> None:
        users, brands, outlets = repos()

        for role in (Role.BRAND_MANAGER, Role.OUTLET_MANAGER):
            with pytest.raises(PermissionDenied):
                await creator(users, brands, outlets).execute(ctx(role), new_user())

    async def test_tenant_admin_cannot_create_a_super_admin(self) -> None:
        """15 §1: escalating to the one cross-tenant role is never a tenant's to do."""
        users, brands, outlets = repos()

        with pytest.raises(PermissionDenied):
            await creator(users, brands, outlets).execute(
                ctx(), new_user(role=Role.SUPER_ADMIN, outlet_ids=frozenset())
            )

    async def test_super_admin_can_create_a_super_admin_without_a_tenant(self) -> None:
        users, brands, outlets = repos()

        created = await creator(users, brands, outlets).execute(
            ctx(Role.SUPER_ADMIN),
            new_user(email="sa2@platform.io", role=Role.SUPER_ADMIN, outlet_ids=frozenset()),
        )

        assert created.tenant_id is None

    async def test_super_admin_must_name_the_tenant_for_a_tenant_bound_role(self) -> None:
        users, brands, outlets = repos()

        with pytest.raises(DomainValidationError):
            await creator(users, brands, outlets).execute(
                ctx(Role.SUPER_ADMIN), new_user(role=Role.TENANT_ADMIN, outlet_ids=frozenset())
            )

    async def test_super_admin_creates_into_the_named_tenant(self) -> None:
        users, brands, outlets = repos()

        created = await creator(users, brands, outlets).execute(
            ctx(Role.SUPER_ADMIN),
            new_user(role=Role.TENANT_ADMIN, tenant_id=TENANT_B, outlet_ids=frozenset()),
        )

        assert created.tenant_id == TENANT_B

    async def test_tenant_admin_cannot_aim_a_new_user_at_another_tenant(self) -> None:
        """`tenant_id` from the caller's token, never from the body (AGENTS §7 #2)."""
        users, brands, outlets = repos()

        created = await creator(users, brands, outlets).execute(
            ctx(), new_user(tenant_id=TENANT_B, outlet_ids=frozenset())
        )

        assert created.tenant_id == TENANT_A  # the body's tenant_id is ignored, not obeyed

    async def test_duplicate_email_is_409(self) -> None:
        existing = User(
            id=uuid.uuid4(),
            tenant_id=TENANT_B,
            email="staff@a.io",
            password_hash="x",
            full_name="Someone",
            role=Role.TENANT_ADMIN,
        )
        users, brands, outlets = repos([existing])

        with pytest.raises(ResourceConflict):
            await creator(users, brands, outlets).execute(ctx(), new_user(outlet_ids=frozenset()))

    async def test_short_password_is_rejected(self) -> None:
        users, brands, outlets = repos()

        with pytest.raises(DomainValidationError):
            await creator(users, brands, outlets).execute(
                ctx(), new_user(password="x" * (MIN_PASSWORD_LENGTH - 1), outlet_ids=frozenset())
            )


class TestAssignmentsStayInsideTheTenant:
    async def test_outlet_of_another_tenant_cannot_be_assigned(self) -> None:
        users, brands, outlets = repos()

        with pytest.raises(EntityNotFound):
            await creator(users, brands, outlets).execute(
                ctx(), new_user(outlet_ids=frozenset({OUTLET_B.id}))
            )

    async def test_brand_of_another_tenant_cannot_be_assigned(self) -> None:
        users, brands, outlets = repos()

        with pytest.raises(EntityNotFound):
            await creator(users, brands, outlets).execute(
                ctx(),
                new_user(
                    role=Role.BRAND_MANAGER,
                    outlet_ids=frozenset(),
                    brand_ids=frozenset({BRAND_B.id}),
                ),
            )

    async def test_a_brand_manager_is_assigned_brands(self) -> None:
        users, brands, outlets = repos()

        created = await creator(users, brands, outlets).execute(
            ctx(),
            new_user(
                email="bm@a.io",
                role=Role.BRAND_MANAGER,
                outlet_ids=frozenset(),
                brand_ids=frozenset({BRAND_A.id}),
            ),
        )

        assert users.brand_assignments[created.id] == {BRAND_A.id}

    async def test_assignments_that_do_not_match_the_role_are_rejected(self) -> None:
        """An outlet_manager scoped by brand (or vice versa) would have an undefined scope."""
        users, brands, outlets = repos()

        with pytest.raises(DomainValidationError):
            await creator(users, brands, outlets).execute(
                ctx(), new_user(role=Role.OUTLET_MANAGER, brand_ids=frozenset({BRAND_A.id}))
            )

    async def test_tenant_admin_takes_no_assignments(self) -> None:
        users, brands, outlets = repos()

        with pytest.raises(DomainValidationError):
            await creator(users, brands, outlets).execute(
                ctx(),
                new_user(
                    email="ta2@a.io",
                    role=Role.TENANT_ADMIN,
                    outlet_ids=frozenset({OUTLET_A.id}),
                ),
            )


def _existing(role: Role = Role.OUTLET_MANAGER, tenant_id: uuid.UUID | None = TENANT_A) -> User:
    return User(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        email=f"{role.value}@a.io",
        password_hash="hashed::old",
        full_name="Staff",
        role=role,
    )


class TestReadAndList:
    async def test_list_is_scoped_to_the_callers_tenant(self) -> None:
        mine, theirs = _existing(), _existing(tenant_id=TENANT_B)
        users, _, _ = repos([mine, theirs])

        rows, total = await ListUsers(users).execute(ctx(), tenant_id=None, page=1, per_page=20)

        assert [u.id for u in rows] == [mine.id]
        assert total == 1

    async def test_reading_a_user_of_another_tenant_is_404(self) -> None:
        theirs = _existing(tenant_id=TENANT_B)
        users, _, _ = repos([theirs])

        with pytest.raises(EntityNotFound):
            await GetUser(users).execute(ctx(), theirs.id)

    async def test_super_admin_must_name_a_tenant_to_list(self) -> None:
        users, _, _ = repos([])

        with pytest.raises(DomainValidationError):
            await ListUsers(users).execute(
                ctx(Role.SUPER_ADMIN), tenant_id=None, page=1, per_page=20
            )


class TestUpdateUser:
    def _updater(
        self, users: FakeUserRepository, brands: FakeBrandRepository, outlets: FakeOutletRepository
    ) -> UpdateUser:
        return UpdateUser(users, brands, outlets, FakeHasher(), FakeClock())

    async def test_password_change_is_rehashed_never_stored_raw(self) -> None:
        user = _existing()
        users, brands, outlets = repos([user])

        updated = await self._updater(users, brands, outlets).execute(
            ctx(), user.id, UserChanges(password="kata-sandi-baru-1")
        )

        assert updated.password_hash == "hashed::kata-sandi-baru-1"

    async def test_short_password_is_rejected_on_update_too(self) -> None:
        user = _existing()
        users, brands, outlets = repos([user])

        with pytest.raises(DomainValidationError):
            await self._updater(users, brands, outlets).execute(
                ctx(), user.id, UserChanges(password="pendek")
            )

    async def test_tenant_admin_cannot_promote_anyone_to_super_admin(self) -> None:
        user = _existing()
        users, brands, outlets = repos([user])

        with pytest.raises(PermissionDenied):
            await self._updater(users, brands, outlets).execute(
                ctx(), user.id, UserChanges(role=Role.SUPER_ADMIN)
            )

    async def test_updating_a_user_of_another_tenant_is_404(self) -> None:
        theirs = _existing(tenant_id=TENANT_B)
        users, brands, outlets = repos([theirs])

        with pytest.raises(EntityNotFound):
            await self._updater(users, brands, outlets).execute(
                ctx(), theirs.id, UserChanges(full_name="dibajak")
            )

    async def test_assignments_can_be_replaced(self) -> None:
        user = _existing()
        users, brands, outlets = repos([user])
        users.outlet_assignments[user.id] = {uuid.uuid4()}

        await self._updater(users, brands, outlets).execute(
            ctx(), user.id, UserChanges(outlet_ids=frozenset({OUTLET_A.id}))
        )

        assert users.outlet_assignments[user.id] == {OUTLET_A.id}

    async def test_replacing_assignments_still_cannot_reach_another_tenant(self) -> None:
        user = _existing()
        users, brands, outlets = repos([user])

        with pytest.raises(EntityNotFound):
            await self._updater(users, brands, outlets).execute(
                ctx(), user.id, UserChanges(outlet_ids=frozenset({OUTLET_B.id}))
            )

    async def test_deactivating_a_user_is_an_update_not_a_delete(self) -> None:
        user = _existing()
        users, brands, outlets = repos([user])

        updated = await self._updater(users, brands, outlets).execute(
            ctx(), user.id, UserChanges(is_active=False)
        )

        assert updated.is_active is False
        assert updated.deleted_at is None


class TestDeleteUser:
    async def test_delete_is_soft_and_hides_the_row(self) -> None:
        user = _existing()
        users, _, _ = repos([user])

        await DeleteUser(users, FakeClock()).execute(ctx(), user.id)

        assert await users.get(user.id) is None

    async def test_deleting_a_user_of_another_tenant_is_404(self) -> None:
        theirs = _existing(tenant_id=TENANT_B)
        users, _, _ = repos([theirs])

        with pytest.raises(EntityNotFound):
            await DeleteUser(users, FakeClock()).execute(ctx(), theirs.id)

    async def test_a_role_that_cannot_manage_users_is_403(self) -> None:
        user = _existing()
        users, _, _ = repos([user])

        with pytest.raises(PermissionDenied):
            await DeleteUser(users, FakeClock()).execute(ctx(Role.BRAND_MANAGER), user.id)
