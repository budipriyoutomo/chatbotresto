"""E6-S2/S3 + E4-S1: POST /webhooks/wuzapi end to end — public, secret-authed, idempotent."""

from __future__ import annotations

import uuid

from app.application.ports.metrics import AI_FAILURE, MESSAGE_RECEIVED, REPLY_LATENCY_MS
from app.domain.entities.brand import Brand
from app.domain.entities.outlet import Outlet
from app.domain.entities.whatsapp_instance import WhatsappInstance
from app.domain.services.fallback_message import fallback_text
from app.domain.value_objects.message_direction import MessageDirection
from tests.api.conftest import Harness

WEBHOOK = "/api/v1/webhooks/wuzapi"
SECRET = "whsec-correct"


async def _seed_instance(api: Harness) -> WhatsappInstance:
    """An outlet with its brand and a paired number — the whole chain the pipeline resolves."""
    tenant_id = uuid.uuid4()
    brand = await api.brands.add(
        Brand(id=uuid.uuid4(), tenant_id=tenant_id, name="Kopi Kita", slug="kopi-kita")
    )
    outlet = await api.outlets.add(
        Outlet(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            brand_id=brand.id,
            name="Sudirman",
            slug="sudirman",
            phone="6281100000001",
        )
    )
    instance = WhatsappInstance(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        outlet_id=outlet.id,
        phone_number="6280000000000",
        wuzapi_instance_id="wz-17",
        wuzapi_token="tok",  # noqa: S106 - fixture value, not a credential
        webhook_secret=SECRET,
    )
    return await api.wa_instances.add(instance)


def _payload(**kw: object) -> dict[str, object]:
    body: dict[str, object] = {
        "instance_id": "wz-17",
        "message_id": "3EB0ABC",
        "from": "+62 812-3456-7890",
        "sender_name": "Andi",
        "type": "text",
        "text": "Halo, jam buka sampai jam berapa?",
    }
    body.update(kw)
    return body


async def test_webhook_needs_no_jwt_but_rejects_wrong_secret(api: Harness) -> None:
    await _seed_instance(api)
    resp = await api.client.post(
        WEBHOOK, json=_payload(), headers={"X-Webhook-Secret": "whsec-wrong"}
    )
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "WEBHOOK_INVALID_SECRET"
    assert api.messages.messages == []


async def test_missing_secret_is_401(api: Harness) -> None:
    await _seed_instance(api)
    resp = await api.client.post(WEBHOOK, json=_payload())
    assert resp.status_code == 401


async def test_unknown_instance_is_401_and_does_not_leak(api: Harness) -> None:
    resp = await api.client.post(
        WEBHOOK,
        json=_payload(instance_id="wz-does-not-exist"),
        headers={"X-Webhook-Secret": SECRET},
    )
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "WEBHOOK_INVALID_SECRET"


async def test_valid_message_is_recorded_and_returns_accepted(api: Harness) -> None:
    instance = await _seed_instance(api)
    resp = await api.client.post(WEBHOOK, json=_payload(), headers={"X-Webhook-Secret": SECRET})

    assert resp.status_code == 200
    assert resp.json()["data"]["status"] == "accepted"

    inbound = api.messages.messages[0]
    assert inbound.direction is MessageDirection.INBOUND
    assert inbound.tenant_id == instance.tenant_id
    assert inbound.content == "Halo, jam buka sampai jam berapa?"
    assert inbound.wa_message_id == "3EB0ABC"


async def test_duplicate_message_id_returns_duplicate_ignored(api: Harness) -> None:
    await _seed_instance(api)
    first = await api.client.post(WEBHOOK, json=_payload(), headers={"X-Webhook-Secret": SECRET})
    assert first.json()["data"]["status"] == "accepted"

    second = await api.client.post(WEBHOOK, json=_payload(), headers={"X-Webhook-Secret": SECRET})
    assert second.status_code == 200
    assert second.json()["data"]["status"] == "duplicate_ignored"
    inbound = [m for m in api.messages.messages if m.direction is MessageDirection.INBOUND]
    assert len(inbound) == 1


async def test_non_text_event_is_ignored(api: Harness) -> None:
    await _seed_instance(api)
    resp = await api.client.post(
        WEBHOOK,
        json=_payload(type="status", message_id=None, text=None),
        headers={"X-Webhook-Secret": SECRET},
    )
    assert resp.status_code == 200
    assert resp.json()["data"]["status"] == "ignored"
    assert api.messages.messages == []


async def test_missing_instance_id_is_422(api: Harness) -> None:
    resp = await api.client.post(
        WEBHOOK, json={"from": "628", "text": "hi"}, headers={"X-Webhook-Secret": SECRET}
    )
    assert resp.status_code == 422


async def test_ai_reply_is_sent_and_recorded_after_the_response(api: Harness) -> None:
    """E5-S2 + E4-S3: inbound recorded → 200 → grounded AI answer goes back out (E6-S4)."""
    instance = await _seed_instance(api)
    resp = await api.client.post(WEBHOOK, json=_payload(), headers={"X-Webhook-Secret": SECRET})
    assert resp.json()["data"]["status"] == "accepted"

    assert api.wa_gateway.sent == [
        {
            "instance_id": "wz-17",
            "to": "6281234567890",
            "text": api.ai.text,
        }
    ]
    inbound, outbound = api.messages.messages
    assert inbound.direction is MessageDirection.INBOUND
    assert outbound.direction is MessageDirection.OUTBOUND
    assert outbound.conversation_id == inbound.conversation_id
    assert outbound.tenant_id == instance.tenant_id
    assert outbound.ai_model == api.ai.model
    assert outbound.ai_latency_ms == api.ai.latency_ms


async def test_prompt_is_grounded_in_the_served_outlet_only(api: Harness) -> None:
    """The context block the model sees carries this outlet, and the customer text as data."""
    await _seed_instance(api)
    await api.client.post(WEBHOOK, json=_payload(), headers={"X-Webhook-Secret": SECRET})

    system, customer = api.ai.calls[0][0], api.ai.calls[0][-1]
    assert "asisten WhatsApp resmi untuk Sudirman (Kopi Kita)" in system.content
    assert "=== DATA OUTLET (satu-satunya sumber kebenaran) ===" in system.content
    assert "Halo, jam buka sampai jam berapa?" in customer.content


async def test_customer_language_is_recorded_and_handed_to_the_model(api: Harness) -> None:
    """E5-S3: id/en/ja — the thread remembers it and the prompt states it."""
    instance = await _seed_instance(api)

    await api.client.post(
        WEBHOOK,
        json=_payload(text="こんにちは、営業時間は何時までですか？"),
        headers={"X-Webhook-Secret": SECRET},
    )

    conversation = await api.conversations.get_by_outlet_and_phone(
        instance.tenant_id, instance.outlet_id, "6281234567890"
    )
    assert conversation is not None
    assert conversation.detected_language == "ja"
    assert "Bahasa pesan terakhir pelanggan terdeteksi: ja" in api.ai.calls[0][0].content


async def test_ai_failure_still_answers_the_customer(api: Harness) -> None:
    """AGENTS §10 #10: a failed generation never leaves a customer unanswered."""
    await _seed_instance(api)
    api.ai.fail = True

    await api.client.post(WEBHOOK, json=_payload(), headers={"X-Webhook-Secret": SECRET})

    assert len(api.wa_gateway.sent) == 1
    outbound = api.messages.messages[-1]
    assert outbound.direction is MessageDirection.OUTBOUND
    assert outbound.ai_model is None  # fallback, not a generated answer
    assert outbound.content == fallback_text("id")
    assert AI_FAILURE in [name for name, _ in api.metrics.counters]


async def test_a_transient_ai_failure_is_retried_before_giving_up(api: Harness) -> None:
    """E5-S5 / 08 §2: the customer gets the real answer when the provider recovers."""
    await _seed_instance(api)
    api.ai.fail_times = 2
    api.ai.text = "Kami buka 09.00-22.00."

    await api.client.post(WEBHOOK, json=_payload(), headers={"X-Webhook-Secret": SECRET})

    assert len(api.ai.calls) == 3  # 1 attempt + 2 retries
    assert api.wa_gateway.sent[0]["text"] == "Kami buka 09.00-22.00."
    assert AI_FAILURE not in [name for name, _ in api.metrics.counters]


async def test_fallback_is_sent_in_the_language_of_the_customer(api: Harness) -> None:
    """E5-S5 / 08 §2: the fallback follows `conversations.detected_language`."""
    await _seed_instance(api)
    api.ai.fail = True

    await api.client.post(
        WEBHOOK,
        json=_payload(text="What time do you open today?"),
        headers={"X-Webhook-Secret": SECRET},
    )

    assert api.wa_gateway.sent[0]["text"] == fallback_text("en")
    failures = [tags for name, tags in api.metrics.counters if name == AI_FAILURE]
    assert failures[0]["reason"] == "AiGenerationFailed"


async def test_webhook_flood_on_one_instance_is_shed_with_200(api: Harness) -> None:
    """07 §8: banjir pesan per instance dibendung; 200 supaya WUZAPI tidak retry berulang."""
    await _seed_instance(api)
    api.webhook_throttle.allow_next = False

    response = await api.client.post(WEBHOOK, json=_payload(), headers={"X-Webhook-Secret": SECRET})

    assert response.status_code == 200
    assert response.json()["data"]["status"] == "rate_limited"
    assert api.messages.messages == []  # nothing recorded
    assert api.dispatcher.dispatched == []  # no reply pipeline scheduled


async def test_message_volume_is_counted_per_outlet(api: Harness) -> None:
    """E7-S1 / 03 §9: jumlah pesan per outlet, dan latensi end-to-end per pesan."""
    instance = await _seed_instance(api)

    await api.client.post(WEBHOOK, json=_payload(), headers={"X-Webhook-Secret": SECRET})

    received = [tags for name, tags in api.metrics.counters if name == MESSAGE_RECEIVED]
    assert len(received) == 1
    assert received[0]["outlet_id"] == str(instance.outlet_id)
    assert REPLY_LATENCY_MS in [name for name, _, _ in api.metrics.measurements]


async def test_a_dropped_event_is_not_counted_as_a_received_message(api: Harness) -> None:
    await _seed_instance(api)
    api.webhook_throttle.allow_next = False

    await api.client.post(WEBHOOK, json=_payload(), headers={"X-Webhook-Secret": SECRET})

    assert MESSAGE_RECEIVED not in [name for name, _ in api.metrics.counters]


async def test_a_forged_secret_never_consumes_the_instance_budget(api: Harness) -> None:
    await _seed_instance(api)

    await api.client.post(WEBHOOK, json=_payload(), headers={"X-Webhook-Secret": "wrong"})

    assert api.webhook_throttle.keys == []


async def test_duplicate_does_not_trigger_a_second_reply(api: Harness) -> None:
    await _seed_instance(api)
    await api.client.post(WEBHOOK, json=_payload(), headers={"X-Webhook-Secret": SECRET})
    await api.client.post(WEBHOOK, json=_payload(), headers={"X-Webhook-Secret": SECRET})

    assert len(api.wa_gateway.sent) == 1
    assert len(api.dispatcher.dispatched) == 1


async def test_rejected_webhook_never_dispatches_a_reply(api: Harness) -> None:
    await _seed_instance(api)
    await api.client.post(WEBHOOK, json=_payload(), headers={"X-Webhook-Secret": "nope"})
    assert api.dispatcher.dispatched == []
    assert api.wa_gateway.sent == []
