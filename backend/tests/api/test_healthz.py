"""E1-S1: the application skeleton boots and serves /healthz with the standard envelope."""

import httpx

from app.main import app


async def test_healthz_returns_ok_envelope() -> None:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/healthz")

    assert response.status_code == 200
    body = response.json()
    assert body["data"]["status"] == "ok"
    assert body["meta"] == {}
