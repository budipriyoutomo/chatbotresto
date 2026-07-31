"""E6-S2/S3 + E4-S1: inbound webhook handling — secret auth, idempotency, resolve, record."""

import uuid

import pytest

from app.application.use_cases.messaging.handle_incoming_message import (
    HandleIncomingMessage,
    InboundMessageEvent,
    WebhookOutcome,
)
from app.domain.entities.whatsapp_instance import WhatsappInstance
from app.domain.errors import WebhookInvalidSecret
from app.domain.value_objects.message_direction import MessageDirection
from tests.fakes import (
    FakeClock,
    FakeConversationRepository,
    FakeMessageRepository,
    FakeWebhookThrottle,
    FakeWhatsappInstanceRepository,
)

TENANT_A = uuid.uuid4()
OUTLET_A = uuid.uuid4()
SECRET = "whsec-correct"


def instance() -> WhatsappInstance:
    return WhatsappInstance(
        id=uuid.uuid4(),
        tenant_id=TENANT_A,
        outlet_id=OUTLET_A,
        phone_number="6280000000000",
        wuzapi_instance_id="wz-17",
        wuzapi_token="tok",
        webhook_secret=SECRET,
    )


def event(**kw: object) -> InboundMessageEvent:
    defaults: dict[str, object] = {
        "instance_id": "wz-17",
        "message_id": "3EB0ABC",
        "from_number": "+62 812-3456-7890",
        "sender_name": "Andi",
        "message_type": "text",
        "text": "Halo, jam buka sampai jam berapa?",
    }
    defaults.update(kw)
    return InboundMessageEvent(**defaults)  # type: ignore[arg-type]


def handler(
    instances: FakeWhatsappInstanceRepository,
    conversations: FakeConversationRepository,
    messages: FakeMessageRepository,
    throttle: FakeWebhookThrottle | None = None,
) -> HandleIncomingMessage:
    return HandleIncomingMessage(
        instances, conversations, messages, FakeClock(), webhook_throttle=throttle
    )


class TestWebhookThrottle:
    """Sprint 4 / 07 §8: banjir pesan pada satu instance dibendung di pintu masuk."""

    async def _seeded(
        self, throttle: FakeWebhookThrottle
    ) -> tuple[HandleIncomingMessage, FakeMessageRepository]:
        instances = FakeWhatsappInstanceRepository()
        await instances.add(instance())
        messages = FakeMessageRepository()
        return handler(instances, FakeConversationRepository(), messages, throttle), messages

    async def test_over_the_cap_the_event_is_dropped_without_being_recorded(self) -> None:
        throttle = FakeWebhookThrottle(allow=False)
        handle, messages = await self._seeded(throttle)

        result = await handle.execute(event(), SECRET)

        assert result.outcome is WebhookOutcome.RATE_LIMITED
        assert result.reply is None  # no reply pipeline is scheduled
        assert messages.messages == []  # nothing written

    async def test_the_budget_is_keyed_by_instance_not_by_customer(self) -> None:
        throttle = FakeWebhookThrottle()
        handle, _ = await self._seeded(throttle)

        await handle.execute(event(), SECRET)

        assert throttle.keys == ["wz-17"]

    async def test_an_unauthenticated_flood_never_consumes_the_budget(self) -> None:
        """Secret first, throttle second — otherwise a guessed instance id could starve a
        real outlet's budget with forged payloads."""
        throttle = FakeWebhookThrottle()
        handle, _ = await self._seeded(throttle)

        with pytest.raises(WebhookInvalidSecret):
            await handle.execute(event(), "whsec-wrong")

        assert throttle.keys == []

    async def test_within_the_cap_nothing_changes(self) -> None:
        throttle = FakeWebhookThrottle()
        handle, messages = await self._seeded(throttle)

        result = await handle.execute(event(), SECRET)

        assert result.outcome is WebhookOutcome.ACCEPTED
        assert len(messages.messages) == 1

    async def test_without_a_throttle_configured_the_gate_is_open(self) -> None:
        instances = FakeWhatsappInstanceRepository()
        await instances.add(instance())
        handle = handler(instances, FakeConversationRepository(), FakeMessageRepository())

        result = await handle.execute(event(), SECRET)

        assert result.outcome is WebhookOutcome.ACCEPTED


class TestSecret:
    async def test_wrong_secret_is_rejected_and_nothing_recorded(self) -> None:
        messages = FakeMessageRepository()
        with pytest.raises(WebhookInvalidSecret):
            await handler(
                FakeWhatsappInstanceRepository([instance()]),
                FakeConversationRepository(),
                messages,
            ).execute(event(), "whsec-wrong")
        assert messages.messages == []

    async def test_unknown_instance_is_rejected_the_same_way(self) -> None:
        with pytest.raises(WebhookInvalidSecret):
            await handler(
                FakeWhatsappInstanceRepository(),  # no instances at all
                FakeConversationRepository(),
                FakeMessageRepository(),
            ).execute(event(), SECRET)


class TestRecording:
    async def test_first_message_creates_conversation_and_inbound_message(self) -> None:
        conversations = FakeConversationRepository()
        messages = FakeMessageRepository()
        result = await handler(
            FakeWhatsappInstanceRepository([instance()]), conversations, messages
        ).execute(event(), SECRET)

        assert result.outcome is WebhookOutcome.ACCEPTED
        convo = await conversations.get(TENANT_A, result.conversation_id)  # type: ignore[arg-type]
        assert convo is not None
        assert convo.outlet_id == OUTLET_A
        assert convo.customer_phone == "6281234567890"  # normalised
        assert convo.customer_name == "Andi"

        assert len(messages.messages) == 1
        msg = messages.messages[0]
        assert msg.direction is MessageDirection.INBOUND
        assert msg.tenant_id == TENANT_A
        assert msg.content == "Halo, jam buka sampai jam berapa?"
        assert msg.wa_message_id == "3EB0ABC"

    async def test_second_message_reuses_the_same_conversation(self) -> None:
        conversations = FakeConversationRepository()
        messages = FakeMessageRepository()
        h = handler(FakeWhatsappInstanceRepository([instance()]), conversations, messages)

        first = await h.execute(event(message_id="m1"), SECRET)
        second = await h.execute(event(message_id="m2", text="lagi"), SECRET)

        assert first.conversation_id == second.conversation_id
        assert len(messages.messages) == 2

    async def test_tenant_and_outlet_come_from_instance_not_payload(self) -> None:
        """A payload cannot smuggle another tenant: scope is taken from the resolved instance."""
        conversations = FakeConversationRepository()
        messages = FakeMessageRepository()
        await handler(
            FakeWhatsappInstanceRepository([instance()]), conversations, messages
        ).execute(event(), SECRET)
        assert messages.messages[0].tenant_id == TENANT_A


class TestLanguage:
    """E5-S3: the thread remembers the customer's language, and the reply context carries it."""

    async def test_language_is_detected_and_stored_on_a_new_conversation(self) -> None:
        conversations = FakeConversationRepository()
        h = handler(
            FakeWhatsappInstanceRepository([instance()]), conversations, FakeMessageRepository()
        )

        result = await h.execute(event(text="Hi, what time do you close?"), SECRET)

        assert result.conversation_id is not None
        stored = await conversations.get(TENANT_A, result.conversation_id)
        assert stored is not None
        assert stored.detected_language == "en"
        assert result.reply is not None
        assert result.reply.detected_language == "en"

    async def test_a_language_switch_updates_the_existing_conversation(self) -> None:
        conversations = FakeConversationRepository()
        h = handler(
            FakeWhatsappInstanceRepository([instance()]), conversations, FakeMessageRepository()
        )

        await h.execute(event(message_id="m1", text="Halo, ada promo apa?"), SECRET)
        second = await h.execute(
            event(message_id="m2", text="Hi, do you have any promo today?"), SECRET
        )

        assert second.conversation_id is not None
        stored = await conversations.get(TENANT_A, second.conversation_id)
        assert stored is not None
        assert stored.detected_language == "en"


class TestIdempotency:
    async def test_duplicate_wa_message_id_is_ignored(self) -> None:
        conversations = FakeConversationRepository()
        messages = FakeMessageRepository()
        h = handler(FakeWhatsappInstanceRepository([instance()]), conversations, messages)

        first = await h.execute(event(message_id="dup"), SECRET)
        second = await h.execute(event(message_id="dup"), SECRET)

        assert first.outcome is WebhookOutcome.ACCEPTED
        assert second.outcome is WebhookOutcome.DUPLICATE
        assert len(messages.messages) == 1


class TestIgnored:
    async def test_non_text_event_is_ignored_without_recording(self) -> None:
        messages = FakeMessageRepository()
        result = await handler(
            FakeWhatsappInstanceRepository([instance()]),
            FakeConversationRepository(),
            messages,
        ).execute(event(message_type="image", text=None, message_id=None), SECRET)
        assert result.outcome is WebhookOutcome.IGNORED
        assert messages.messages == []

    async def test_unparseable_sender_is_ignored(self) -> None:
        messages = FakeMessageRepository()
        result = await handler(
            FakeWhatsappInstanceRepository([instance()]),
            FakeConversationRepository(),
            messages,
        ).execute(event(from_number="not-a-number"), SECRET)
        assert result.outcome is WebhookOutcome.IGNORED
        assert messages.messages == []
