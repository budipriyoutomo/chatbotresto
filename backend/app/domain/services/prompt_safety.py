"""E5-S6: defuse prompt structure inside untrusted text (12 §1.5).

The prompt has exactly two structural markers the model relies on to tell instructions from
data: the ``\"\"\"`` fence around a customer turn (12 §2.3) and the ``===`` boundary of the DATA
OUTLET block (12 §2.2). Text that reaches the prompt from outside the template — a customer's
WhatsApp message, a menu description typed by a tenant user — must not be able to write either
one, or it could close its own container early and have the remainder read as system rules.

Both functions **preserve the content** and only break the marker. Dropping the text would lose
a real question; a spaced-out marker still reads naturally to a human and to the model, while
no longer matching the sequence the structure is built from.
"""

from __future__ import annotations

FENCE = '"""'
BLOCK_MARKER = "==="

_FENCE_REPLACEMENT = '" " "'
_BLOCK_REPLACEMENT = "= = ="


def neutralise_fence(text: str) -> str:
    """Break every ``\"\"\"`` in ``text`` so a customer turn cannot close its own fence."""
    # Runs longer than three quotes collapse to a single defused marker; repeating until the
    # sequence is gone means `""""""` cannot leave a fresh fence behind after one pass.
    while FENCE in text:
        text = text.replace(FENCE, _FENCE_REPLACEMENT)
    return text


def neutralise_block_markers(text: str) -> str:
    """Break every ``===`` in ``text`` so tenant data cannot forge the DATA OUTLET boundary."""
    while BLOCK_MARKER in text:
        text = text.replace(BLOCK_MARKER, _BLOCK_REPLACEMENT)
    return text
