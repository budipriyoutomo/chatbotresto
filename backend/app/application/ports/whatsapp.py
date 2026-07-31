"""WhatsApp provider port (04 §3.2). The application layer never imports an HTTP client.

Implemented by ``infrastructure/gateways/wuzapi_gateway.py``. Every method raises
``WhatsappGatewayUnavailable`` when the provider is unreachable or answers with an error, so
use cases decide the fallback rather than the adapter (03 §4.4).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from app.application.use_cases.messaging.handle_incoming_message import ReplyContext


@dataclass(frozen=True)
class GatewayInstance:
    """Identity of a session created at the provider — the token is a secret."""

    instance_id: str
    token: str


@dataclass(frozen=True)
class PairingCode:
    """QR payload the outlet's phone scans as a WhatsApp linked device (08 §3)."""

    qr_base64: str
    expires_in: int | None = None


class WhatsappGateway(Protocol):
    async def create_instance(
        self, *, label: str, webhook_url: str, webhook_secret: str
    ) -> GatewayInstance: ...

    async def request_pairing_qr(self, *, instance_id: str, token: str) -> PairingCode: ...

    async def fetch_status(self, *, instance_id: str, token: str) -> str: ...

    async def delete_instance(self, *, instance_id: str, token: str) -> None: ...

    async def send_text(self, *, instance_id: str, token: str, to: str, text: str) -> str | None:
        """Send a text message; return the provider message id if known.

        Raises ``WhatsappGatewayUnavailable`` on any transport/non-2xx error so the caller owns
        the retry policy (03 §4.4).
        """
        ...


class ReplyThrottle(Protocol):
    """Caps AI/echo replies per customer number to hold back spam and cost (07 §8, E6-S6)."""

    # Positional-only: one throttle implementation backs several caps, and each names its key
    # differently (customer number here, instance id in WebhookThrottle).
    def allow(self, customer_phone: str, /) -> bool:
        """Register an attempt and return False when the per-number window is exhausted."""
        ...


class WebhookThrottle(Protocol):
    """Caps inbound webhook events per instance to hold back a message flood (07 §8)."""

    def allow(self, instance_id: str, /) -> bool:
        """Register an event and return False when this instance's window is exhausted."""
        ...


class ReplyDispatcher(Protocol):
    """Runs the async reply pipeline for a recorded inbound message.

    Scheduled as a background task by the webhook so the request returns 200 immediately; the
    implementation opens its own DB session since the request's session is already closed.
    """

    async def dispatch(self, ctx: ReplyContext) -> None: ...
