"""E5-S5: pesan fallback mengikuti bahasa yang terdeteksi di percakapan (08 §2)."""

from __future__ import annotations

import pytest

from app.domain.services.fallback_message import SUPPORTED_FALLBACK_LANGUAGES, fallback_text
from app.domain.services.language_detection import DEFAULT_LANGUAGE


class TestFallbackText:
    def test_indonesian_is_the_default_language(self) -> None:
        assert fallback_text(DEFAULT_LANGUAGE) == fallback_text("")

    @pytest.mark.parametrize("language", sorted(SUPPORTED_FALLBACK_LANGUAGES))
    def test_every_supported_language_has_its_own_non_empty_text(self, language: str) -> None:
        text = fallback_text(language)

        assert text.strip()
        if language != DEFAULT_LANGUAGE:
            assert text != fallback_text(DEFAULT_LANGUAGE)

    def test_unknown_language_falls_back_to_indonesian(self) -> None:
        assert fallback_text("xx") == fallback_text(DEFAULT_LANGUAGE)

    def test_language_code_is_matched_case_insensitively_and_ignores_region(self) -> None:
        assert fallback_text("EN") == fallback_text("en")
        assert fallback_text("en-US") == fallback_text("en")

    def test_covers_every_language_the_detector_can_emit(self) -> None:
        # The detector is the only producer of these codes (E5-S3); a code it can return with
        # no text of its own would silently answer the customer in the wrong language.
        from app.domain.services.language_detection import _SCRIPT_PATTERNS

        detectable = {code for code, _ in _SCRIPT_PATTERNS} | {"id", "en"}
        assert detectable <= SUPPORTED_FALLBACK_LANGUAGES

    def test_no_english_leaks_into_the_indonesian_text(self) -> None:
        # Before E5-S5 the fallback was one bilingual blob; each language now stands alone.
        assert "Sorry" not in fallback_text("id")
        assert "Maaf" not in fallback_text("en")
