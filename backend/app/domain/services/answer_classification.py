"""E7-S6: recognising a "saya tidak punya informasi itu" answer (12 §5, 03 §10).

**Read this before trusting the number it produces.** Two different things get counted in the
analytics, and only one of them is exact:

* **fallback** — the pipeline never got an answer (AI down, unconfigured, empty completion) and
  sent the canned text. Recorded exactly: ``messages.ai_model IS NULL`` (E4-S3).
* **"tidak tahu"** — the model *did* answer, and the answer was a refusal to invent (prompt
  rule 2, 12 §2.1). Nothing in the schema records that, so it is recovered here by matching
  phrases against the reply text. That is a **heuristic**: a model free to phrase things its
  own way will sometimes decline in words this list does not contain, and a genuine answer
  could contain one by coincidence.

The trustworthy version needs the pipeline to record the fact at generation time rather than
reconstruct it later — either a marker the model emits (prompt v4, stripped before sending) or
a boolean column written by ``GenerateAiReply``. Both are product decisions about prompt
behaviour, so they are raised rather than assumed (10-CLAUDE.md §7).

Patterns are SQL ``LIKE`` patterns on purpose: the count runs as one aggregate query rather
than by loading every reply into Python, so the phrase list has to be something the repository
can hand to the database.
"""

from __future__ import annotations

# One entry per language the bot can answer in (see fallback_message.py for the same set).
# Lower-cased and matched case-insensitively by the repository.
DONT_KNOW_PATTERNS: tuple[str, ...] = (
    # Indonesian
    "%tidak memiliki informasi%",
    "%tidak punya informasi%",
    "%belum ada informasi%",
    "%tidak tersedia di data%",
    # English
    "%don't have that information%",
    "%do not have that information%",
    "%i don't have%",
    "%no information about%",
    # Japanese / Korean / Chinese
    "%情報がありません%",
    "%わかりません%",
    "%정보가 없%",
    "%没有相关信息%",
    # Thai / Arabic / Russian
    "%ไม่มีข้อมูล%",
    "%لا تتوفر لدي%",
    "%нет информации%",
)


def looks_like_dont_know(text: str) -> bool:
    """Best-effort: did this reply decline to answer? Approximate — see the module docstring."""
    lowered = text.lower()
    return any(pattern.strip("%") in lowered for pattern in DONT_KNOW_PATTERNS)
