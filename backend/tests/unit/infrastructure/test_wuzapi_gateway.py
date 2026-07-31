"""E6-S1: WUZAPI adapter — request shape, response parsing, and failure normalisation.

Driven through httpx.MockTransport so the assumed contract (07 §9) is pinned in one place:
when the real WUZAPI shape is verified, these tests are what change first.
"""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from app.domain.errors import WhatsappGatewayUnavailable
from app.infrastructure.gateways.wuzapi_gateway import WuzapiGateway


def gateway_with(handler: Any) -> WuzapiGateway:
    return WuzapiGateway(
        "http://wuzapi.test", "admin-token", transport=httpx.MockTransport(handler)
    )


def json_response(payload: dict[str, Any], status: int = 200) -> httpx.Response:
    return httpx.Response(status, json={"code": status, "data": payload})


class TestCreateInstance:
    async def test_returns_instance_id_and_token(self) -> None:
        seen: dict[str, Any] = {}

        def handler(request: httpx.Request) -> httpx.Response:
            seen["url"] = str(request.url)
            seen["auth"] = request.headers.get("Authorization")
            return json_response({"id": "wz-17", "token": "tok-17"})

        async with gateway_with(handler) as gw:
            created = await gw.create_instance(
                label="sudirman", webhook_url="https://api.test/hook", webhook_secret="s3cr3t"
            )

        assert (created.instance_id, created.token) == ("wz-17", "tok-17")
        assert seen["url"] == "http://wuzapi.test/admin/users"
        assert seen["auth"] == "admin-token"

    async def test_missing_token_in_response_is_unavailable(self) -> None:
        async with gateway_with(lambda _r: json_response({"id": "wz-17"})) as gw:
            with pytest.raises(WhatsappGatewayUnavailable):
                await gw.create_instance(label="x", webhook_url="u", webhook_secret="s")

    async def test_error_status_is_unavailable(self) -> None:
        async with gateway_with(lambda _r: httpx.Response(500, json={})) as gw:
            with pytest.raises(WhatsappGatewayUnavailable):
                await gw.create_instance(label="x", webhook_url="u", webhook_secret="s")

    async def test_transport_error_is_unavailable(self) -> None:
        def boom(_request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("connection refused")

        async with gateway_with(boom) as gw:
            with pytest.raises(WhatsappGatewayUnavailable):
                await gw.create_instance(label="x", webhook_url="u", webhook_secret="s")

    async def test_non_json_body_is_unavailable(self) -> None:
        async with gateway_with(lambda _r: httpx.Response(200, text="<html>oops</html>")) as gw:
            with pytest.raises(WhatsappGatewayUnavailable):
                await gw.create_instance(label="x", webhook_url="u", webhook_secret="s")


class TestPairingAndStatus:
    async def test_qr_uses_the_instance_token_not_the_admin_token(self) -> None:
        seen: dict[str, Any] = {}

        def handler(request: httpx.Request) -> httpx.Response:
            seen["token"] = request.headers.get("Token")
            return json_response({"QRCode": "QR==", "ttl": 60})

        async with gateway_with(handler) as gw:
            code = await gw.request_pairing_qr(instance_id="wz-17", token="tok-17")

        assert code.qr_base64 == "QR=="
        assert code.expires_in == 60
        assert seen["token"] == "tok-17"

    @pytest.mark.parametrize(
        ("payload", "expected"),
        [
            ({"Connected": True, "LoggedIn": True}, "connected"),
            ({"Connected": True, "LoggedIn": False}, "pairing"),
            ({"Connected": False, "LoggedIn": False}, "disconnected"),
            ({}, "disconnected"),
        ],
    )
    async def test_status_mapping(self, payload: dict[str, Any], expected: str) -> None:
        async with gateway_with(lambda _r: json_response(payload)) as gw:
            assert await gw.fetch_status(instance_id="wz-17", token="tok-17") == expected


class TestSendText:
    async def test_posts_body_with_instance_token_and_returns_message_id(self) -> None:
        seen: dict[str, Any] = {}

        def handler(request: httpx.Request) -> httpx.Response:
            seen["path"] = request.url.path
            seen["token"] = request.headers.get("Token")
            seen["body"] = json.loads(request.content)
            return json_response({"Id": "out-99"})

        async with gateway_with(handler) as gw:
            sent = await gw.send_text(
                instance_id="wz-17", token="tok-17", to="6281234567890", text="halo"
            )

        assert sent == "out-99"
        assert seen["path"] == "/chat/send/text"
        assert seen["token"] == "tok-17"
        assert seen["body"] == {"Phone": "6281234567890", "Body": "halo"}

    async def test_missing_id_in_response_is_not_an_error(self) -> None:
        """A provider that does not echo an id still counts as sent — we just have no id."""
        async with gateway_with(lambda _r: json_response({})) as gw:
            assert await gw.send_text(instance_id="w", token="t", to="628", text="x") is None

    async def test_error_status_is_unavailable_so_the_caller_can_retry(self) -> None:
        async with gateway_with(lambda _r: httpx.Response(502, json={})) as gw:
            with pytest.raises(WhatsappGatewayUnavailable):
                await gw.send_text(instance_id="w", token="t", to="628", text="x")


class TestDelete:
    async def test_logs_out_then_removes_the_user(self) -> None:
        calls: list[tuple[str, str]] = []

        def handler(request: httpx.Request) -> httpx.Response:
            calls.append((request.method, request.url.path))
            return httpx.Response(200, json={"code": 200, "data": {}})

        async with gateway_with(handler) as gw:
            await gw.delete_instance(instance_id="wz-17", token="tok-17")

        assert calls == [("POST", "/session/logout"), ("DELETE", "/admin/users/wz-17")]


async def test_missing_base_url_is_a_configuration_error() -> None:
    with pytest.raises(RuntimeError):
        WuzapiGateway("", "admin-token")
