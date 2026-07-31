"""WUZAPI adapter for the WhatsappGateway port (03 §4).

⚠️ The real WUZAPI request/response shapes are still an open question (07 §9) — the paths and
field names below follow the documented assumption and are the single place to correct once the
contract is verified against the deployed version. Everything above this file is unaffected.

Failures are normalised: any transport error, timeout, or non-2xx answer becomes
``WhatsappGatewayUnavailable`` so callers never see an httpx exception leak upward.
"""

from __future__ import annotations

from types import TracebackType
from typing import Any

import httpx

from app.application.ports.whatsapp import GatewayInstance, PairingCode
from app.domain.errors import WhatsappGatewayUnavailable

_DEFAULT_TIMEOUT = 15.0


class WuzapiGateway:
    def __init__(
        self,
        base_url: str,
        admin_token: str,
        *,
        timeout: float = _DEFAULT_TIMEOUT,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        if not base_url:
            raise RuntimeError("WUZAPI_BASE_URL is not configured")
        # `transport` exists so tests can pin the assumed WUZAPI contract without a live server.
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            timeout=timeout,
            headers={"Authorization": admin_token},
            transport=transport,
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def __aenter__(self) -> WuzapiGateway:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        await self.aclose()

    async def create_instance(
        self, *, label: str, webhook_url: str, webhook_secret: str
    ) -> GatewayInstance:
        body = await self._request(
            "POST",
            "/admin/users",
            json={
                "name": label,
                "webhook": webhook_url,
                "events": "Message",
                "webhook_secret": webhook_secret,
            },
        )
        instance_id = _require_str(body, "id")
        token = _require_str(body, "token")
        return GatewayInstance(instance_id=instance_id, token=token)

    async def request_pairing_qr(self, *, instance_id: str, token: str) -> PairingCode:
        body = await self._request("GET", "/session/qr", token=token)
        return PairingCode(qr_base64=_require_str(body, "QRCode"), expires_in=_opt_int(body, "ttl"))

    async def fetch_status(self, *, instance_id: str, token: str) -> str:
        body = await self._request("GET", "/session/status", token=token)
        if bool(body.get("Connected")) and bool(body.get("LoggedIn")):
            return "connected"
        return "pairing" if bool(body.get("Connected")) else "disconnected"

    async def delete_instance(self, *, instance_id: str, token: str) -> None:
        await self._request("POST", "/session/logout", token=token)
        await self._request("DELETE", f"/admin/users/{instance_id}")

    async def send_text(self, *, instance_id: str, token: str, to: str, text: str) -> str | None:
        body = await self._request(
            "POST", "/chat/send/text", token=token, json={"Phone": to, "Body": text}
        )
        message_id = body.get("Id")
        return message_id if isinstance(message_id, str) else None

    async def _request(
        self,
        method: str,
        path: str,
        *,
        token: str | None = None,
        json: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        # Per-instance calls authenticate with that instance's token, not the admin token.
        headers = {"Token": token} if token else None
        try:
            response = await self._client.request(method, path, json=json, headers=headers)
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise WhatsappGatewayUnavailable(
                f"WUZAPI returned {exc.response.status_code} for {method} {path}"
            ) from exc
        except httpx.HTTPError as exc:
            raise WhatsappGatewayUnavailable(f"WUZAPI unreachable for {method} {path}") from exc
        return _payload(response)


def _payload(response: httpx.Response) -> dict[str, Any]:
    """WUZAPI wraps successful results in ``{"code":…, "data": {...}}``."""
    if not response.content:
        return {}
    try:
        body = response.json()
    except ValueError as exc:
        raise WhatsappGatewayUnavailable("WUZAPI returned a non-JSON body") from exc
    if isinstance(body, dict):
        data = body.get("data", body)
        if isinstance(data, dict):
            return data
    raise WhatsappGatewayUnavailable("WUZAPI returned an unexpected body shape")


def _require_str(body: dict[str, Any], key: str) -> str:
    value = body.get(key)
    if not isinstance(value, str) or not value:
        raise WhatsappGatewayUnavailable(f"WUZAPI response is missing {key!r}")
    return value


def _opt_int(body: dict[str, Any], key: str) -> int | None:
    value = body.get(key)
    return value if isinstance(value, int) else None
