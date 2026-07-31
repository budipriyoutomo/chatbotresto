"""E6-S1: WhatsApp phone number normalisation and connection status value objects."""

import pytest

from app.domain.errors import DomainValidationError
from app.domain.value_objects.phone_number import normalize_phone_number
from app.domain.value_objects.whatsapp_status import WhatsappStatus


class TestNormalizePhoneNumber:
    def test_strips_plus_and_separators(self) -> None:
        assert normalize_phone_number("+62 812-3456-7890") == "6281234567890"

    def test_strips_parentheses_and_dots(self) -> None:
        assert normalize_phone_number("(62) 812.3456.7890") == "6281234567890"

    def test_already_normalised_passes_through(self) -> None:
        assert normalize_phone_number("6281234567890") == "6281234567890"

    @pytest.mark.parametrize(
        "raw",
        [
            "",
            "   ",
            "62812345",  # too short (< 9 digits)
            "6281234567890123456",  # too long (> 15 digits)
            "62812abc7890",  # letters
            "0812-3456-7890",  # local format: country code required
        ],
    )
    def test_rejects_invalid(self, raw: str) -> None:
        with pytest.raises(DomainValidationError):
            normalize_phone_number(raw)


class TestWhatsappStatus:
    def test_has_the_three_erd_states(self) -> None:
        assert {s.value for s in WhatsappStatus} == {"disconnected", "pairing", "connected"}

    def test_parses_known_value(self) -> None:
        assert WhatsappStatus("connected") is WhatsappStatus.CONNECTED

    def test_from_gateway_maps_unknown_to_disconnected(self) -> None:
        assert WhatsappStatus.from_gateway("something-new") is WhatsappStatus.DISCONNECTED
        assert WhatsappStatus.from_gateway("CONNECTED") is WhatsappStatus.CONNECTED
