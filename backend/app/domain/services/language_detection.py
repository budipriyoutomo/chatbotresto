"""E5-S3: detect the customer's language so the reply comes back in it (02-PRD F5, 12 §1).

Deliberately dependency-free and deliberately small. Two stages:

1. **Script** — a message written in kana, hangul, han, thai, arabic, or cyrillic is decided by
   its writing system alone; that signal is far stronger than any word list.
2. **Marker words** — for latin script, count common Indonesian vs English function words.

The result is a *hint*, not a verdict: it is stored on the conversation (used by the fallback
message, 08 §2) and passed to the model, which still follows the language of the message in
front of it. Indonesian is the default because it is the product's primary market — a wrong
guess on a two-word message costs nothing, since the model reads the message itself too.

A statistical library (lingua/langdetect) would classify better; adding one is a dependency
decision for the team (AGENTS.md §7), not something to slip in here.
"""

from __future__ import annotations

import re

DEFAULT_LANGUAGE = "id"

# Order matters: japanese is checked before han, because japanese text mixes kana with kanji.
_SCRIPT_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("ja", re.compile(r"[぀-ヿ]")),  # hiragana + katakana
    ("ko", re.compile(r"[가-힯]")),  # hangul
    ("zh", re.compile(r"[一-鿿]")),  # han without kana → chinese
    ("th", re.compile(r"[฀-๿]")),
    ("ar", re.compile(r"[؀-ۿ]")),
    ("ru", re.compile(r"[Ѐ-ӿ]")),
)

_ID_MARKERS = frozenset(
    """
    apa berapa kapan dimana bagaimana jam buka tutup ada tidak nggak gak yang dan atau saya
    aku kamu mau bisa boleh harga promo diskon menu pesan antar makan minum enak murah
    halo hai selamat terima kasih tolong ini itu untuk dengan sudah belum masih juga
    dong kak bang mbak ya iya sih deh nya cabang alamat lokasi
    """.split()
)

_EN_MARKERS = frozenset(
    """
    what when where how much many why which is are do does did can could would the and or
    you your i my we open close closed price prices menu order delivery food drink eat
    hi hello good thanks thank please have has any there today tomorrow time branch address
    location available
    """.split()
)

_WORDS = re.compile(r"[a-z']+")


def detect_language(text: str) -> str:
    """Best-effort ISO-639-1 code for ``text``; ``"id"`` when there is nothing to go on."""
    for code, pattern in _SCRIPT_PATTERNS:
        if pattern.search(text):
            return code

    words = set(_WORDS.findall(text.lower()))
    indonesian = len(words & _ID_MARKERS)
    english = len(words & _EN_MARKERS)
    if english > indonesian:
        return "en"
    return DEFAULT_LANGUAGE
