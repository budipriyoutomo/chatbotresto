"""E5-S5: the canned answer a customer gets when the AI pipeline cannot produce one (08 §2).

The text is a product promise, not an implementation detail: a customer must never be left
without a reply (AGENTS.md §10 #10), and the reply must be in the language of the conversation
(`conversations.detected_language`, E5-S3). It says only two true things — we cannot answer
right now, and the outlet can be contacted directly — so it can never contradict the outlet's
data the way an invented answer would.

One entry per language :mod:`app.domain.services.language_detection` can emit; anything else
resolves to Indonesian, the product's primary market.
"""

from __future__ import annotations

from app.domain.services.language_detection import DEFAULT_LANGUAGE

_FALLBACK_TEXTS: dict[str, str] = {
    "id": (
        "Maaf, sistem kami sedang bermasalah sehingga belum bisa menjawab sekarang. "
        "Silakan coba lagi sebentar lagi atau hubungi outlet kami langsung."
    ),
    "en": (
        "Sorry, our system is having trouble right now and cannot answer yet. "
        "Please try again shortly or contact the outlet directly."
    ),
    "ja": (
        "申し訳ありません。ただいまシステムに不具合が発生しており、お答えできません。"
        "しばらくしてからもう一度お試しいただくか、店舗まで直接お問い合わせください。"
    ),
    "ko": (
        "죄송합니다. 현재 시스템에 문제가 있어 답변을 드릴 수 없습니다. "
        "잠시 후 다시 시도하시거나 매장으로 직접 문의해 주세요."
    ),
    "zh": "抱歉，我们的系统目前出现故障，暂时无法回复。请稍后再试，或直接联系门店。",
    "th": ("ขออภัย ระบบของเราขัดข้องจึงยังไม่สามารถตอบได้ในขณะนี้ กรุณาลองใหม่อีกครั้งในภายหลัง หรือติดต่อร้านโดยตรง"),
    "ar": (
        "عذرًا، يواجه نظامنا مشكلة حاليًا ولا يمكننا الرد الآن. "
        "يرجى المحاولة مرة أخرى بعد قليل أو التواصل مع الفرع مباشرة."
    ),
    "ru": (
        "Извините, в нашей системе сейчас сбой, и мы пока не можем ответить. "
        "Пожалуйста, попробуйте позже или свяжитесь с рестораном напрямую."
    ),
}

SUPPORTED_FALLBACK_LANGUAGES = frozenset(_FALLBACK_TEXTS)


def fallback_text(language: str) -> str:
    """Fallback message for ``language``; Indonesian for anything unrecognised."""
    # Tolerant of the tag shapes a future detector or client hint might carry ("EN", "en-US").
    code = language.strip().lower().split("-")[0]
    return _FALLBACK_TEXTS.get(code, _FALLBACK_TEXTS[DEFAULT_LANGUAGE])
