"""E1-S2/E2-S3: pure domain value objects — role capabilities, slug, opening hours, timezone."""

import pytest

from app.domain.errors import DomainValidationError
from app.domain.value_objects.opening_hours import OpeningHours
from app.domain.value_objects.role import Role
from app.domain.value_objects.slug import validate_slug
from app.domain.value_objects.timezone import validate_timezone


class TestRole:
    def test_super_admin_is_only_role_not_requiring_tenant(self) -> None:
        assert Role.SUPER_ADMIN.requires_tenant is False
        assert Role.TENANT_ADMIN.requires_tenant is True
        assert Role.BRAND_MANAGER.requires_tenant is True
        assert Role.OUTLET_MANAGER.requires_tenant is True

    def test_only_super_admin_manages_tenants(self) -> None:
        assert Role.SUPER_ADMIN.can_manage_tenants() is True
        assert Role.TENANT_ADMIN.can_manage_tenants() is False

    def test_sa_and_ta_manage_organization(self) -> None:
        assert Role.SUPER_ADMIN.can_manage_organization() is True
        assert Role.TENANT_ADMIN.can_manage_organization() is True
        assert Role.BRAND_MANAGER.can_manage_organization() is False
        assert Role.OUTLET_MANAGER.can_manage_organization() is False

    def test_role_is_str_enum(self) -> None:
        assert Role("tenant_admin") is Role.TENANT_ADMIN
        assert Role.TENANT_ADMIN.value == "tenant_admin"


class TestSlug:
    @pytest.mark.parametrize("value", ["resto", "kopi-kenangan", "outlet-01", "a"])
    def test_valid_slug_returned_unchanged(self, value: str) -> None:
        assert validate_slug(value) == value

    @pytest.mark.parametrize(
        "value", ["Resto", "kopi kenangan", "-lead", "trail-", "double--dash", "", "a" * 101]
    )
    def test_invalid_slug_rejected(self, value: str) -> None:
        with pytest.raises(DomainValidationError):
            validate_slug(value)


class TestOpeningHours:
    def test_empty_is_allowed(self) -> None:
        assert OpeningHours.from_dict({}).to_dict() == {}

    def test_valid_hours_normalized(self) -> None:
        raw = {"mon": [{"open": "09:00", "close": "22:00"}]}
        assert OpeningHours.from_dict(raw).to_dict() == raw

    def test_unknown_day_rejected(self) -> None:
        with pytest.raises(DomainValidationError):
            OpeningHours.from_dict({"funday": [{"open": "09:00", "close": "10:00"}]})

    def test_bad_time_format_rejected(self) -> None:
        with pytest.raises(DomainValidationError):
            OpeningHours.from_dict({"mon": [{"open": "9am", "close": "22:00"}]})

    def test_open_after_close_rejected(self) -> None:
        with pytest.raises(DomainValidationError):
            OpeningHours.from_dict({"mon": [{"open": "22:00", "close": "09:00"}]})


class TestTimezone:
    def test_valid_timezone_returned(self) -> None:
        assert validate_timezone("Asia/Jakarta") == "Asia/Jakarta"

    def test_invalid_timezone_rejected(self) -> None:
        with pytest.raises(DomainValidationError):
            validate_timezone("Mars/Olympus")
