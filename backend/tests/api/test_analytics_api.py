"""E7-S6: /analytics end to end — amplop, rasio, scope per assignment (03 §10, 15 §2)."""

from __future__ import annotations

import uuid

from app.application.ports.repositories import DailyAnalytics, OutletAnalytics
from app.domain.entities.brand import Brand
from app.domain.entities.outlet import Outlet
from app.domain.value_objects.role import Role
from tests.api.conftest import Harness, make_user

TENANT_A = uuid.uuid4()
ANALYTICS = "/api/v1/analytics"
PASSWORD = "kata-sandi-panjang"


def _row(outlet_id: uuid.UUID, **kw: int) -> OutletAnalytics:
    defaults: dict[str, int] = {
        "conversations": 5,
        "inbound_messages": 20,
        "outbound_messages": 20,
        "fallback_replies": 2,
        "unknown_replies": 4,
        "ai_latency_ms_avg": 900,
        "ai_latency_ms_p95": 1800,
    }
    defaults.update(kw)
    return OutletAnalytics(outlet_id=outlet_id, **defaults)  # type: ignore[arg-type]


async def _outlet(api: Harness, slug: str) -> Outlet:
    brand = await api.brands.add(
        Brand(id=uuid.uuid4(), tenant_id=TENANT_A, name=slug, slug=f"b-{slug}")
    )
    return await api.outlets.add(
        Outlet(id=uuid.uuid4(), tenant_id=TENANT_A, brand_id=brand.id, name=slug, slug=slug)
    )


async def _auth(api: Harness, role: Role, email: str) -> dict[str, str]:
    user = make_user(role, TENANT_A, email, PASSWORD)
    await api.users.add(user)
    return api.auth(user)


async def test_unauthenticated_request_is_401(api: Harness) -> None:
    assert (await api.client.get(f"{ANALYTICS}/outlets")).status_code == 401


async def test_rates_carry_the_counts_they_came_from(api: Harness) -> None:
    """A bare rate hides that it was 2-of-20; an operator needs the denominator."""
    outlet = await _outlet(api, "sudirman")
    api.analytics.rows = [_row(outlet.id)]
    headers = await _auth(api, Role.TENANT_ADMIN, "ta@a.io")

    resp = await api.client.get(f"{ANALYTICS}/outlets", headers=headers)

    assert resp.status_code == 200
    row = resp.json()["data"][0]
    assert row["outbound_messages"] == 20
    assert row["fallback_replies"] == 2
    assert row["fallback_rate"] == 0.1
    assert row["unknown_replies"] == 4
    assert row["unknown_rate"] == 0.2
    assert row["ai_latency_ms_p95"] == 1800


async def test_the_payload_admits_the_unknown_rate_is_a_heuristic(api: Harness) -> None:
    """Stated in the response, not only in the docs — whoever plots it must know."""
    outlet = await _outlet(api, "sudirman")
    api.analytics.rows = [_row(outlet.id)]
    headers = await _auth(api, Role.TENANT_ADMIN, "ta2@a.io")

    resp = await api.client.get(f"{ANALYTICS}/outlets", headers=headers)

    assert resp.json()["meta"]["unknown_rate_is_approximate"] is True
    assert "starts_at" in resp.json()["meta"]


async def test_a_zero_denominator_does_not_blow_up(api: Harness) -> None:
    outlet = await _outlet(api, "sepi")
    api.analytics.rows = [
        _row(outlet.id, outbound_messages=0, fallback_replies=0, unknown_replies=0)
    ]
    headers = await _auth(api, Role.TENANT_ADMIN, "ta3@a.io")

    resp = await api.client.get(f"{ANALYTICS}/outlets", headers=headers)

    assert resp.status_code == 200
    assert resp.json()["data"][0]["fallback_rate"] == 0.0


async def test_an_outlet_manager_only_sees_their_own_numbers(api: Harness) -> None:
    mine = await _outlet(api, "sudirman")
    theirs = await _outlet(api, "thamrin")
    api.analytics.rows = [_row(mine.id), _row(theirs.id)]

    om = make_user(Role.OUTLET_MANAGER, TENANT_A, "om@a.io", PASSWORD)
    await api.users.add(om)
    api.users.outlet_assignments[om.id] = {mine.id}

    resp = await api.client.get(f"{ANALYTICS}/outlets", headers=api.auth(om))

    assert [r["outlet_id"] for r in resp.json()["data"]] == [str(mine.id)]


async def test_an_unassigned_manager_sees_nothing_not_everything(api: Harness) -> None:
    outlet = await _outlet(api, "sudirman")
    api.analytics.rows = [_row(outlet.id)]
    headers = await _auth(api, Role.OUTLET_MANAGER, "om2@a.io")

    resp = await api.client.get(f"{ANALYTICS}/outlets", headers=headers)

    assert resp.json()["data"] == []


async def test_a_backwards_window_is_a_400_not_a_500(api: Harness) -> None:
    headers = await _auth(api, Role.TENANT_ADMIN, "ta4@a.io")

    resp = await api.client.get(
        f"{ANALYTICS}/outlets",
        params={"starts_at": "2026-08-01T00:00:00Z", "ends_at": "2026-07-01T00:00:00Z"},
        headers=headers,
    )

    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_daily_series_returns_a_row_per_day(api: Harness) -> None:
    import datetime as dt

    api.analytics.daily = [
        DailyAnalytics(
            day=dt.date(2026, 7, 30),
            inbound_messages=4,
            outbound_messages=4,
            fallback_replies=0,
            unknown_replies=1,
        )
    ]
    headers = await _auth(api, Role.TENANT_ADMIN, "ta5@a.io")

    resp = await api.client.get(f"{ANALYTICS}/daily", headers=headers)

    assert resp.status_code == 200
    assert resp.json()["data"][0]["day"] == "2026-07-30"


async def test_analytics_are_read_only(api: Harness) -> None:
    headers = await _auth(api, Role.TENANT_ADMIN, "ta6@a.io")

    for method in ("POST", "PATCH", "DELETE"):
        resp = await api.client.request(method, f"{ANALYTICS}/outlets", json={}, headers=headers)
        assert resp.status_code == 405, f"{method} → {resp.status_code}"
