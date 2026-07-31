"""E3-S1/S2/S3: catalog domain — Money, promo window, brand→outlet override (14 §5)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from app.domain.entities.faq import Faq
from app.domain.entities.menu_item import MenuItem
from app.domain.entities.promotion import Promotion
from app.domain.errors import DomainValidationError
from app.domain.services.catalog_resolution import resolve_overrides
from app.domain.value_objects.money import Money

TENANT = uuid.uuid4()
BRAND = uuid.uuid4()
OUTLET = uuid.uuid4()
OTHER_OUTLET = uuid.uuid4()


def menu(name: str, *, outlet_id: uuid.UUID | None, price: str = "24000") -> MenuItem:
    return MenuItem(
        id=uuid.uuid4(),
        tenant_id=TENANT,
        brand_id=BRAND,
        outlet_id=outlet_id,
        name=name,
        price=Money(Decimal(price)),
    )


class TestMoney:
    def test_defaults_to_idr_and_keeps_amount(self) -> None:
        money = Money(Decimal("24000.50"))
        assert money.amount == Decimal("24000.50")
        assert money.currency == "IDR"

    def test_currency_is_normalized_to_upper_case(self) -> None:
        assert Money(Decimal("1"), "sgd").currency == "SGD"

    def test_negative_amount_is_rejected(self) -> None:
        with pytest.raises(DomainValidationError):
            Money(Decimal("-1"))

    def test_more_than_two_decimals_is_rejected(self) -> None:
        with pytest.raises(DomainValidationError):
            Money(Decimal("10.001"))

    @pytest.mark.parametrize("currency", ["ID", "IDRX", "12A", ""])
    def test_invalid_currency_code_is_rejected(self, currency: str) -> None:
        with pytest.raises(DomainValidationError):
            Money(Decimal("1"), currency)


class TestPromotionWindow:
    def _promo(
        self, starts: datetime, ends: datetime | None, *, is_active: bool = True
    ) -> Promotion:
        return Promotion(
            id=uuid.uuid4(),
            tenant_id=TENANT,
            brand_id=BRAND,
            outlet_id=None,
            title="Diskon Jumat",
            description="Diskon 20% tiap Jumat",
            starts_at=starts,
            ends_at=ends,
            is_active=is_active,
        )

    def test_running_inside_window(self) -> None:
        promo = self._promo(datetime(2026, 7, 1, tzinfo=UTC), datetime(2026, 8, 1, tzinfo=UTC))
        assert promo.is_running_at(datetime(2026, 7, 20, tzinfo=UTC)) is True

    def test_not_running_before_start(self) -> None:
        promo = self._promo(datetime(2026, 7, 1, tzinfo=UTC), datetime(2026, 8, 1, tzinfo=UTC))
        assert promo.is_running_at(datetime(2026, 6, 30, tzinfo=UTC)) is False

    def test_not_running_after_end(self) -> None:
        promo = self._promo(datetime(2026, 7, 1, tzinfo=UTC), datetime(2026, 8, 1, tzinfo=UTC))
        assert promo.is_running_at(datetime(2026, 8, 2, tzinfo=UTC)) is False

    def test_open_ended_promo_keeps_running(self) -> None:
        promo = self._promo(datetime(2026, 7, 1, tzinfo=UTC), None)
        assert promo.is_running_at(datetime(2030, 1, 1, tzinfo=UTC)) is True

    def test_inactive_promo_never_runs(self) -> None:
        promo = self._promo(datetime(2026, 7, 1, tzinfo=UTC), None, is_active=False)
        assert promo.is_running_at(datetime(2026, 7, 2, tzinfo=UTC)) is False


class TestResolveOverrides:
    """14 §5: outlet row wins over the brand default carrying the same name."""

    def test_outlet_row_overrides_brand_row_with_same_name(self) -> None:
        brand_row = menu("Es Kopi Susu", outlet_id=None, price="24000")
        outlet_row = menu("Es Kopi Susu", outlet_id=OUTLET, price="26000")

        resolved = resolve_overrides([brand_row, outlet_row], OUTLET, key=lambda m: m.name)

        assert [m.id for m in resolved] == [outlet_row.id]
        assert resolved[0].price.amount == Decimal("26000")

    def test_name_match_ignores_case_and_padding(self) -> None:
        brand_row = menu("Es Kopi Susu", outlet_id=None)
        outlet_row = menu("  es kopi susu ", outlet_id=OUTLET)

        resolved = resolve_overrides([brand_row, outlet_row], OUTLET, key=lambda m: m.name)

        assert [m.id for m in resolved] == [outlet_row.id]

    def test_brand_defaults_and_outlet_locals_are_merged(self) -> None:
        brand_only = menu("Nasi Goreng", outlet_id=None)
        outlet_only = menu("Kopi Tubruk", outlet_id=OUTLET)

        resolved = resolve_overrides([brand_only, outlet_only], OUTLET, key=lambda m: m.name)

        assert {m.id for m in resolved} == {brand_only.id, outlet_only.id}

    def test_rows_of_another_outlet_are_never_included(self) -> None:
        foreign = menu("Menu Cabang Lain", outlet_id=OTHER_OUTLET)
        brand_row = menu("Nasi Goreng", outlet_id=None)

        resolved = resolve_overrides([brand_row, foreign], OUTLET, key=lambda m: m.name)

        assert [m.id for m in resolved] == [brand_row.id]

    def test_outlet_row_wins_regardless_of_row_order(self) -> None:
        outlet_row = menu("Es Kopi Susu", outlet_id=OUTLET, price="26000")
        brand_row = menu("Es Kopi Susu", outlet_id=None, price="24000")

        resolved = resolve_overrides([outlet_row, brand_row], OUTLET, key=lambda m: m.name)

        assert [m.id for m in resolved] == [outlet_row.id]

    def test_brand_order_is_preserved(self) -> None:
        first = menu("A", outlet_id=None)
        second = menu("B", outlet_id=None)
        override = menu("A", outlet_id=OUTLET)

        resolved = resolve_overrides([first, second, override], OUTLET, key=lambda m: m.name)

        assert [m.name for m in resolved] == ["A", "B"]
        assert resolved[0].id == override.id

    def test_works_for_faqs_keyed_by_question(self) -> None:
        brand_faq = Faq(
            id=uuid.uuid4(),
            tenant_id=TENANT,
            brand_id=BRAND,
            outlet_id=None,
            question="Apakah ada parkir?",
            answer="Ada, gratis.",
        )
        outlet_faq = Faq(
            id=uuid.uuid4(),
            tenant_id=TENANT,
            brand_id=BRAND,
            outlet_id=OUTLET,
            question="Apakah ada parkir?",
            answer="Parkir motor saja.",
        )

        resolved = resolve_overrides([brand_faq, outlet_faq], OUTLET, key=lambda f: f.question)

        assert [f.answer for f in resolved] == ["Parkir motor saja."]
