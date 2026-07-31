"""E1-S1 + E7-S1: /healthz — amplop standar, dan sejak Sprint 4 ikut memeriksa DB (09 §6)."""

from __future__ import annotations

from collections.abc import Awaitable, Callable

import httpx
from fastapi import FastAPI

from app.api import deps
from app.main import create_app

DbProbe = Callable[[], Awaitable[None]]


def _app_with(probe: DbProbe) -> FastAPI:
    """The real app, with only the DB probe replaced — routing and envelope stay production."""
    app = create_app()
    app.dependency_overrides[deps.get_db_probe] = lambda: probe
    return app


async def _get(app: FastAPI) -> httpx.Response:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get("/healthz")


async def _reachable() -> None:
    return None


async def test_healthz_returns_the_standard_envelope() -> None:
    response = await _get(_app_with(_reachable))

    assert response.status_code == 200
    body = response.json()
    assert body["data"]["status"] == "ok"
    assert body["meta"] == {}


async def test_healthz_needs_no_authentication() -> None:
    """The probe runs before any token exists — an auth wall would break the orchestrator."""
    response = await _get(_app_with(_reachable))

    assert response.status_code == 200


class TestDatabaseProbe:
    """09 §6: healthcheck harus benar-benar menyentuh DB, bukan sekadar membuktikan proses hidup.

    Container yang menjawab 200 padahal DB-nya mati akan lolos dari load balancer dan terus
    menerima trafik — persis kegagalan yang ingin dideteksi.
    """

    async def test_a_reachable_database_reports_ok(self) -> None:
        probed = False

        async def probe() -> None:
            nonlocal probed
            probed = True

        response = await _get(_app_with(probe))

        assert probed is True
        assert response.json()["data"] == {"status": "ok", "database": "ok"}

    async def test_an_unreachable_database_is_503_not_200(self) -> None:
        async def probe() -> None:
            raise ConnectionError("could not connect to postgres")

        response = await _get(_app_with(probe))

        assert response.status_code == 503
        body = response.json()
        assert body["data"]["status"] == "degraded"
        assert body["data"]["database"] == "unavailable"

    async def test_the_failure_reason_is_not_leaked_to_the_caller(self) -> None:
        """/healthz is unauthenticated — a DSN or driver error in the body is an information
        leak (AGENTS §10 #6). The detail belongs in the log, not the response."""

        async def probe() -> None:
            raise ConnectionError(
                "connection to server at 10.0.0.5, port 5432 failed: password authentication failed"
            )

        response = await _get(_app_with(probe))

        assert "10.0.0.5" not in response.text
        assert "password" not in response.text
