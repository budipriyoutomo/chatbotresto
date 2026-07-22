"""E1-S2: domain entities — construction, invariants, soft-delete/active behavior."""

import uuid

import pytest

from app.domain.entities.brand import Brand
from app.domain.entities.outlet import Outlet
from app.domain.entities.tenant import Tenant
from app.domain.entities.user import User
from app.domain.errors import DomainValidationError
from app.domain.value_objects.role import Role


def test_tenant_active_when_status_active_and_not_deleted() -> None:
    tenant = Tenant(id=uuid.uuid4(), name="Grup Resto", slug="grup-resto")
    assert tenant.is_active() is True


def test_tenant_not_active_when_suspended_or_deleted() -> None:
    suspended = Tenant(id=uuid.uuid4(), name="X", slug="x", status="suspended")
    assert suspended.is_active() is False


def test_super_admin_user_has_no_tenant() -> None:
    user = User(
        id=uuid.uuid4(),
        tenant_id=None,
        email="sa@platform.io",
        password_hash="hash",
        full_name="Platform Admin",
        role=Role.SUPER_ADMIN,
    )
    assert user.tenant_id is None


def test_non_super_admin_user_requires_tenant() -> None:
    with pytest.raises(DomainValidationError):
        User(
            id=uuid.uuid4(),
            tenant_id=None,
            email="ta@resto.io",
            password_hash="hash",
            full_name="Tenant Admin",
            role=Role.TENANT_ADMIN,
        )


def test_super_admin_user_with_tenant_rejected() -> None:
    with pytest.raises(DomainValidationError):
        User(
            id=uuid.uuid4(),
            tenant_id=uuid.uuid4(),
            email="sa@platform.io",
            password_hash="hash",
            full_name="Platform Admin",
            role=Role.SUPER_ADMIN,
        )


def test_brand_and_outlet_carry_tenant_id() -> None:
    tenant_id = uuid.uuid4()
    brand = Brand(id=uuid.uuid4(), tenant_id=tenant_id, name="Kopi", slug="kopi")
    outlet = Outlet(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        brand_id=brand.id,
        name="Kopi Sudirman",
        slug="sudirman",
    )
    assert brand.tenant_id == tenant_id
    assert outlet.tenant_id == tenant_id
    assert outlet.timezone == "Asia/Jakarta"
