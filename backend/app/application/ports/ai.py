"""AI provider port (04 §3.2, AGENTS.md §5). The application layer never imports an HTTP client.

Implemented by ``infrastructure/gateways/openrouter_client.py``. The adapter owns the model
name (from ``OPENROUTER_DEFAULT_MODEL``) so no use case can hardcode one, and normalises every
transport/non-2xx failure to ``AiGenerationFailed`` — the caller decides the fallback (03 §4.4).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal, Protocol

Role = Literal["system", "user", "assistant"]


@dataclass(frozen=True)
class AiMessage:
    role: Role
    content: str


@dataclass(frozen=True)
class AiCompletion:
    """What the model answered, plus the metadata recorded on the outbound row (E4-S3)."""

    text: str
    model: str
    latency_ms: int


class AiGateway(Protocol):
    async def complete(
        self, messages: Sequence[AiMessage], *, temperature: float, max_tokens: int
    ) -> AiCompletion:
        """Run one chat completion.

        Raises ``AiGenerationFailed`` on timeout, non-2xx, or an unusable body.
        """
        ...
