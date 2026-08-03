"""15 §4: setiap aksi tulis operator meninggalkan jejak — siapa, kapan, apa, dari peran mana."""

from __future__ import annotations

import logging
import uuid

import pytest

from app.domain.entities.brand import Brand
from app.domain.entities.tenant import Tenant
from app.domain.value_objects.role import Role
from tests.api.conftest import Harness, make_user

TENANT_A = uuid.uuid4()
PASSWORD = "kata-sandi-panjang"


async def _ta(api: Harness, email: str = "ta@a.io") -> tuple[dict[str, str], uuid.UUID]:
    user = make_user(Role.TENANT_ADMIN, TENANT_A, email, PASSWORD)
    await api.users.add(user)
    return api.auth(user), user.id


def _audit_lines(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.name == "app.audit"]


async def test_a_successful_write_names_who_did_what(
    api: Harness, caplog: pytest.LogCaptureFixture
) -> None:
    headers, user_id = await _ta(api)
    await api.tenants.add(Tenant(id=TENANT_A, name="Grup", slug="grup-audit"))

    with caplog.at_level(logging.INFO, logger="app.audit"):
        response = await api.client.post(
            "/api/v1/brands",
            json={"tenant_id": str(TENANT_A), "name": "Kopi", "slug": "kopi"},
            headers=headers,
        )

    assert response.status_code == 201, response.text
    line = _audit_lines(caplog)[0]
    assert "action=POST" in line
    assert "path=/api/v1/brands" in line
    assert "status=201" in line
    assert f"user_id={user_id}" in line
    assert "role=tenant_admin" in line
    assert f"tenant_id={TENANT_A}" in line


async def test_a_rejected_write_is_audited_too(
    api: Harness, caplog: pytest.LogCaptureFixture
) -> None:
    """Percobaan yang ditolak justru lebih menarik daripada yang berhasil."""
    bm = make_user(Role.BRAND_MANAGER, TENANT_A, "bm@a.io", PASSWORD)
    await api.users.add(bm)

    with caplog.at_level(logging.INFO, logger="app.audit"):
        response = await api.client.post(
            "/api/v1/brands",
            json={"tenant_id": str(TENANT_A), "name": "X", "slug": "x"},
            headers=api.auth(bm),
        )

    assert response.status_code == 403
    line = _audit_lines(caplog)[0]
    assert "status=403" in line
    assert f"user_id={bm.id}" in line
    assert "role=brand_manager" in line


async def test_an_unauthenticated_write_attempt_still_leaves_a_line(
    api: Harness, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO, logger="app.audit"):
        await api.client.post("/api/v1/brands", json={"name": "X", "slug": "x"})

    line = _audit_lines(caplog)[0]
    assert "user_id=anonymous" in line
    assert "status=401" in line


async def test_reads_are_not_audited(api: Harness, caplog: pytest.LogCaptureFixture) -> None:
    """Jejak audit adalah tentang perubahan; membanjirinya dengan GET membuatnya tak terbaca."""
    headers, _ = await _ta(api, "ta2@a.io")

    with caplog.at_level(logging.INFO, logger="app.audit"):
        await api.client.get("/api/v1/brands", headers=headers)

    assert _audit_lines(caplog) == []


async def test_the_request_body_never_reaches_the_audit_line(
    api: Harness, caplog: pytest.LogCaptureFixture
) -> None:
    """Body memuat password & data pelanggan — identifier saja yang boleh (AGENTS §7 #6)."""
    headers, _ = await _ta(api, "ta3@a.io")

    with caplog.at_level(logging.INFO, logger="app.audit"):
        await api.client.post(
            "/api/v1/users",
            json={
                "email": "baru@a.io",
                "password": "rahasia-sekali-panjang",
                "full_name": "Baru",
                "role": "tenant_admin",
            },
            headers=headers,
        )

    line = _audit_lines(caplog)[0]
    assert "rahasia-sekali-panjang" not in line
    assert "baru@a.io" not in line


async def test_the_webhook_is_not_part_of_the_operator_audit_trail(
    api: Harness, caplog: pytest.LogCaptureFixture
) -> None:
    """Trafik mesin ber-secret per-instance, bukan aksi operator — dan volumenya akan menenggelamkan
    jejak yang sebenarnya ingin dibaca."""
    with caplog.at_level(logging.INFO, logger="app.audit"):
        await api.client.post(
            "/api/v1/webhooks/wuzapi",
            json={"instance_id": "wz-17", "from": "628", "type": "text", "text": "hi"},
            headers={"X-Webhook-Secret": "whatever"},
        )

    assert _audit_lines(caplog) == []


async def test_every_write_verb_is_covered(api: Harness, caplog: pytest.LogCaptureFixture) -> None:
    headers, _ = await _ta(api, "ta4@a.io")
    brand = await api.brands.add(
        Brand(id=uuid.uuid4(), tenant_id=TENANT_A, name="Kopi", slug="kopi-audit")
    )

    with caplog.at_level(logging.INFO, logger="app.audit"):
        await api.client.patch(f"/api/v1/brands/{brand.id}", json={"name": "Baru"}, headers=headers)
        await api.client.delete(f"/api/v1/brands/{brand.id}", headers=headers)

    actions = [line.split("action=")[1].split(" ")[0] for line in _audit_lines(caplog)]
    assert actions == ["PATCH", "DELETE"]
