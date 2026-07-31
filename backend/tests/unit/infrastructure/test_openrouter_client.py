"""E5-S2: pin the OpenRouter request/response contract without a live API (respx-style mock)."""

from __future__ import annotations

import httpx
import pytest

from app.application.ports.ai import AiMessage
from app.domain.errors import AiGenerationFailed
from app.infrastructure.gateways.openrouter_client import OpenRouterGateway

PROMPT = [AiMessage(role="system", content="aturan"), AiMessage(role="user", content="halo")]


def gateway(handler: object, *, model: str = "anthropic/claude") -> OpenRouterGateway:
    transport = httpx.MockTransport(handler)  # type: ignore[arg-type]
    return OpenRouterGateway("key-123", model, transport=transport)


def ok_body(text: str = "Halo juga!", model: str = "anthropic/claude") -> dict[str, object]:
    return {"model": model, "choices": [{"message": {"role": "assistant", "content": text}}]}


async def test_request_shape_carries_model_messages_and_parameters() -> None:
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("Authorization")
        seen["body"] = httpx.Response(200, content=request.content).json()
        return httpx.Response(200, json=ok_body())

    async with gateway(handler) as client:
        await client.complete(PROMPT, temperature=0.3, max_tokens=400)

    assert seen["url"] == "https://openrouter.ai/api/v1/chat/completions"
    assert seen["auth"] == "Bearer key-123"
    assert seen["body"] == {
        "model": "anthropic/claude",
        "messages": [
            {"role": "system", "content": "aturan"},
            {"role": "user", "content": "halo"},
        ],
        "temperature": 0.3,
        "max_tokens": 400,
    }


async def test_answer_and_latency_are_returned() -> None:
    async with gateway(lambda _r: httpx.Response(200, json=ok_body("Halo juga!"))) as client:
        completion = await client.complete(PROMPT, temperature=0.3, max_tokens=400)

    assert completion.text == "Halo juga!"
    assert completion.model == "anthropic/claude"
    assert completion.latency_ms >= 0


async def test_routed_model_from_the_response_wins_over_the_requested_one() -> None:
    body = ok_body(model="anthropic/claude-routed")
    async with gateway(lambda _r: httpx.Response(200, json=body)) as client:
        completion = await client.complete(PROMPT, temperature=0.3, max_tokens=400)

    assert completion.model == "anthropic/claude-routed"


@pytest.mark.parametrize("status", [401, 429, 500, 503])
async def test_non_2xx_becomes_ai_generation_failed(status: int) -> None:
    async with gateway(lambda _r: httpx.Response(status, json={"error": "nope"})) as client:
        with pytest.raises(AiGenerationFailed):
            await client.complete(PROMPT, temperature=0.3, max_tokens=400)


async def test_transport_error_becomes_ai_generation_failed() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("boom", request=request)

    async with gateway(handler) as client:
        with pytest.raises(AiGenerationFailed):
            await client.complete(PROMPT, temperature=0.3, max_tokens=400)


@pytest.mark.parametrize(
    "body",
    [
        {"choices": []},
        {"choices": [{"message": {}}]},
        {"choices": "bukan list"},
        {},
        [],
    ],
)
async def test_unusable_bodies_become_ai_generation_failed(body: object) -> None:
    async with gateway(lambda _r: httpx.Response(200, json=body)) as client:
        with pytest.raises(AiGenerationFailed):
            await client.complete(PROMPT, temperature=0.3, max_tokens=400)


async def test_non_json_body_becomes_ai_generation_failed() -> None:
    async with gateway(lambda _r: httpx.Response(200, content=b"<html>oops</html>")) as client:
        with pytest.raises(AiGenerationFailed):
            await client.complete(PROMPT, temperature=0.3, max_tokens=400)


def test_missing_configuration_fails_loudly() -> None:
    with pytest.raises(RuntimeError):
        OpenRouterGateway("", "anthropic/claude")
    with pytest.raises(RuntimeError):
        OpenRouterGateway("key", "")
