"""E7-S6: heuristik pengenal jawaban "tidak tahu" (12 §5) — dan batasnya."""

from __future__ import annotations

import pytest

from app.domain.services.answer_classification import DONT_KNOW_PATTERNS, looks_like_dont_know


class TestLooksLikeDontKnow:
    @pytest.mark.parametrize(
        "reply",
        [
            "Maaf, saya tidak memiliki informasi itu. Silakan hubungi outlet kami.",
            "Saya tidak punya informasi mengenai hal tersebut.",
            "Sorry, I don't have that information — please contact the outlet.",
            "申し訳ありません、その情報がありません。",
        ],
    )
    def test_recognises_a_refusal_to_invent(self, reply: str) -> None:
        assert looks_like_dont_know(reply) is True

    @pytest.mark.parametrize(
        "reply",
        [
            "Es Kopi Susu harganya IDR 24000.00.",
            "Kami buka 09.00-22.00 setiap hari.",
            "We open at 9 and close at 10 pm.",
        ],
    )
    def test_a_real_answer_is_not_counted_as_a_refusal(self, reply: str) -> None:
        assert looks_like_dont_know(reply) is False

    def test_matching_ignores_case(self) -> None:
        assert looks_like_dont_know("SAYA TIDAK MEMILIKI INFORMASI ITU") is True

    def test_every_pattern_is_a_usable_sql_like_pattern(self) -> None:
        # The repository hands these straight to ILIKE ANY(...), so a pattern without wildcards
        # would silently only match a reply that equals it exactly.
        for pattern in DONT_KNOW_PATTERNS:
            assert pattern.startswith("%") and pattern.endswith("%")
            assert pattern.strip("%")

    def test_the_heuristic_is_known_to_miss_paraphrases(self) -> None:
        """Pins the limitation rather than hiding it: this *is* a refusal, and we do not see it.

        If this ever starts passing, the metric got better and the docstring in
        `answer_classification.py` (plus 12 §5) should be updated to match.
        """
        paraphrase = "Wah, itu di luar yang saya ketahui — coba tanya langsung ke outletnya ya."

        assert looks_like_dont_know(paraphrase) is False
