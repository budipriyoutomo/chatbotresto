"""OpenRouter adapter for the AiGateway port (03 §4, AGENTS.md §5).

The model name lives here, read from ``OPENROUTER_DEFAULT_MODEL`` — changing models is an env
change, never a code change (AGENTS.md §10 #2). Timeout is 30s per 12 §4; retry is the
caller's decision (E5-S5), so this adapter fails fast and normalises everything — transport
error, timeout, non-2xx, unusable body — to ``AiGenerationFailed``.
"""

from __future__ import annotations

import time
from collections.abc import Sequence
from types import TracebackType
from typing import Any

import httpx

from app.application.ports.ai import AiCompletion, AiMessage
from app.domain.errors import AiGenerationFailed

DEFAULT_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_TIMEOUT = 30.0  # 12 §4


class OpenRouterGateway:
    def __init__(
        self,
        api_key: str,
        model: str,
        *,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = DEFAULT_TIMEOUT,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        if not api_key or not model:
            raise RuntimeError("OPENROUTER_API_KEY and OPENROUTER_DEFAULT_MODEL are required")
        self._model = model
        # `transport` exists so tests can pin the request/response contract without a live API.
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            timeout=timeout,
            headers={"Authorization": f"Bearer {api_key}"},
            transport=transport,
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def __aenter__(self) -> OpenRouterGateway:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        await self.aclose()

    async def complete(
        self, messages: Sequence[AiMessage], *, temperature: float, max_tokens: int
    ) -> AiCompletion:
        payload = {
            "model": self._model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        started = time.perf_counter()
        try:
            response = await self._client.post("/chat/completions", json=payload)
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise AiGenerationFailed(f"OpenRouter returned {exc.response.status_code}") from exc
        except httpx.HTTPError as exc:
            raise AiGenerationFailed("OpenRouter unreachable") from exc
        latency_ms = int((time.perf_counter() - started) * 1000)

        body = _json_body(response)
        # The answering model is echoed back and may differ from the requested one (routing),
        # so record what actually answered rather than what was asked for.
        model = body.get("model")
        return AiCompletion(
            text=_first_choice_text(body),
            model=model if isinstance(model, str) and model else self._model,
            latency_ms=latency_ms,
        )


def _json_body(response: httpx.Response) -> dict[str, Any]:
    try:
        body = response.json()
    except ValueError as exc:
        raise AiGenerationFailed("OpenRouter returned a non-JSON body") from exc
    if not isinstance(body, dict):
        raise AiGenerationFailed("OpenRouter returned an unexpected body shape")
    return body


def _first_choice_text(body: dict[str, Any]) -> str:
    choices = body.get("choices")
    if not isinstance(choices, list) or not choices:
        raise AiGenerationFailed("OpenRouter returned no choices")
    message = choices[0].get("message") if isinstance(choices[0], dict) else None
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str):
        raise AiGenerationFailed("OpenRouter choice carried no text content")
    return content
