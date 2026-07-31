"""E5-S3: language detection — id/en plus a non-latin script (02-PRD F5)."""

from __future__ import annotations

import pytest

from app.domain.services.language_detection import DEFAULT_LANGUAGE, detect_language


@pytest.mark.parametrize(
    "text",
    [
        "Halo kak, jam buka sampai jam berapa ya?",
        "Ada promo apa hari ini?",
        "Berapa harga es kopi susu?",
    ],
)
def test_indonesian_messages(text: str) -> None:
    assert detect_language(text) == "id"


@pytest.mark.parametrize(
    "text",
    [
        "Hi, what time do you close today?",
        "How much is the iced coffee?",
        "Do you have any promo available?",
    ],
)
def test_english_messages(text: str) -> None:
    assert detect_language(text) == "en"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("こんにちは、営業時間は何時までですか？", "ja"),
        ("안녕하세요, 몇 시까지 영업하나요?", "ko"),
        ("你们几点关门？", "zh"),
        ("สวัสดีครับ ปิดกี่โมง", "th"),
        ("مرحبا، متى تغلقون؟", "ar"),
        ("Здравствуйте, когда вы закрываетесь?", "ru"),
    ],
)
def test_non_latin_scripts_are_decided_by_writing_system(text: str, expected: str) -> None:
    assert detect_language(text) == expected


def test_japanese_wins_over_han_when_kana_is_present() -> None:
    """Japanese mixes kana with kanji — checking han first would misread it as Chinese."""
    assert detect_language("営業時間はいつですか") == "ja"


@pytest.mark.parametrize("text", ["", "   ", "?!?", "12345", "ok"])
def test_unusable_input_falls_back_to_the_default(text: str) -> None:
    assert detect_language(text) == DEFAULT_LANGUAGE == "id"


def test_mixed_message_follows_the_dominant_marker_count() -> None:
    assert detect_language("Hello, what time do you open? terima kasih") == "en"
