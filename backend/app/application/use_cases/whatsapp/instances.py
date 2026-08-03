"""E6-S1: register, pair, inspect, list, and delete an outlet's WhatsApp instance (08 §3).

The tenant of an instance is always derived from its outlet — never taken from client input —
and every read demands the caller's scope, so an instance of another tenant is a 404.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID, uuid4

from app.application.context import RequestContext
from app.application.ports.clock import Clock
from app.application.ports.repositories import OutletRepository, WhatsappInstanceRepository
from app.application.ports.security import SecretGenerator
from app.application.ports.whatsapp import PairingCode, WhatsappGateway
from app.domain.entities.outlet import Outlet
from app.domain.entities.whatsapp_instance import WhatsappInstance
from app.domain.errors import (
    DomainValidationError,
    EntityNotFound,
    PermissionDenied,
    ResourceConflict,
    WhatsappGatewayUnavailable,
)
from app.domain.value_objects.phone_number import normalize_phone_number
from app.domain.value_objects.role import Role
from app.domain.value_objects.whatsapp_status import WhatsappStatus


@dataclass(frozen=True)
class NewWhatsappInstance:
    outlet_id: UUID
    phone_number: str


class RegisterWhatsappInstance:
    def __init__(
        self,
        instances: WhatsappInstanceRepository,
        outlets: OutletRepository,
        gateway: WhatsappGateway,
        secrets: SecretGenerator,
        clock: Clock,
        webhook_url: str,
    ) -> None:
        self._instances = instances
        self._outlets = outlets
        self._gateway = gateway
        self._secrets = secrets
        self._clock = clock
        self._webhook_url = webhook_url

    async def execute(self, ctx: RequestContext, data: NewWhatsappInstance) -> WhatsappInstance:
        if not ctx.role.can_manage_whatsapp():
            raise PermissionDenied("role cannot register WhatsApp instances")
        outlet = await _load_scoped_outlet(self._outlets, ctx, data.outlet_id)
        phone_number = normalize_phone_number(data.phone_number)

        # Both guards run before the provider is touched: a rejected registration must not
        # leave an orphan session behind at WUZAPI.
        if await self._instances.get_by_outlet(outlet.id) is not None:
            raise ResourceConflict("outlet already has a WhatsApp instance")
        if await self._instances.get_by_phone_number(phone_number) is not None:
            raise ResourceConflict(f"WhatsApp number already registered: {phone_number}")

        webhook_secret = self._secrets.generate()
        created = await self._gateway.create_instance(
            label=_label_for(outlet),
            webhook_url=self._webhook_url,
            webhook_secret=webhook_secret,
        )
        now = self._clock.now()
        return await self._instances.add(
            WhatsappInstance(
                id=uuid4(),
                tenant_id=outlet.tenant_id,
                outlet_id=outlet.id,
                phone_number=phone_number,
                wuzapi_instance_id=created.instance_id,
                wuzapi_token=created.token,
                webhook_secret=webhook_secret,
                status=WhatsappStatus.DISCONNECTED,
                created_at=now,
                updated_at=now,
            )
        )


class PairWhatsappInstance:
    def __init__(
        self, instances: WhatsappInstanceRepository, gateway: WhatsappGateway, clock: Clock
    ) -> None:
        self._instances = instances
        self._gateway = gateway
        self._clock = clock

    async def execute(self, ctx: RequestContext, instance_id: UUID) -> PairingCode:
        if not ctx.role.can_manage_whatsapp():
            raise PermissionDenied("role cannot pair WhatsApp instances")
        instance = await _load_scoped_instance(self._instances, ctx, instance_id)
        qr = await self._gateway.request_pairing_qr(
            instance_id=instance.wuzapi_instance_id, token=instance.wuzapi_token
        )
        instance.apply_status(WhatsappStatus.PAIRING, self._clock.now())
        await self._instances.update(instance.tenant_id, instance)
        return qr


class GetWhatsappInstanceStatus:
    """Reads the live state from the provider and persists it when it has moved.

    Any role may read status — it carries no tenant data beyond what the caller's scope
    already grants, and outlet managers need it to see whether their number is up (E6-S5).
    """

    def __init__(
        self, instances: WhatsappInstanceRepository, gateway: WhatsappGateway, clock: Clock
    ) -> None:
        self._instances = instances
        self._gateway = gateway
        self._clock = clock

    async def execute(self, ctx: RequestContext, instance_id: UUID) -> WhatsappInstance:
        instance = await _load_scoped_instance(self._instances, ctx, instance_id)
        try:
            reported = WhatsappStatus.from_gateway(
                await self._gateway.fetch_status(
                    instance_id=instance.wuzapi_instance_id, token=instance.wuzapi_token
                )
            )
        except WhatsappGatewayUnavailable:
            # Provider down: report the last known state rather than failing the read.
            return instance
        if reported is not instance.status:
            instance.apply_status(reported, self._clock.now())
            return await self._instances.update(instance.tenant_id, instance)
        return instance


class ListWhatsappInstances:
    def __init__(self, instances: WhatsappInstanceRepository) -> None:
        self._instances = instances

    async def execute(
        self,
        ctx: RequestContext,
        tenant_id: UUID | None,
        outlet_id: UUID | None,
        page: int,
        per_page: int,
    ) -> tuple[list[WhatsappInstance], int]:
        if ctx.is_super_admin:
            if tenant_id is None:
                raise DomainValidationError(
                    "super_admin must specify tenant_id to list WhatsApp instances"
                )
            scope = tenant_id
        else:
            scope = ctx.require_tenant_id()
        return await self._instances.list(
            scope, outlet_id, limit=per_page, offset=(page - 1) * per_page
        )


class DeleteWhatsappInstance:
    def __init__(self, instances: WhatsappInstanceRepository, gateway: WhatsappGateway) -> None:
        self._instances = instances
        self._gateway = gateway

    async def execute(self, ctx: RequestContext, instance_id: UUID) -> None:
        if not ctx.role.can_manage_whatsapp():
            raise PermissionDenied("role cannot delete WhatsApp instances")
        instance = await _load_scoped_instance(self._instances, ctx, instance_id)
        try:
            await self._gateway.delete_instance(
                instance_id=instance.wuzapi_instance_id, token=instance.wuzapi_token
            )
        except WhatsappGatewayUnavailable:
            # Best effort: an unreachable provider must not strand the row, otherwise the
            # outlet can never be re-registered. The dangling session is cleaned up manually.
            pass
        await self._instances.delete(instance.tenant_id, instance.id)


def _label_for(outlet: Outlet) -> str:
    """Human-readable name shown in the WUZAPI console — no tenant data beyond the outlet."""
    return f"{outlet.slug}-{outlet.id}"


async def _load_scoped_outlet(
    outlets: OutletRepository, ctx: RequestContext, outlet_id: UUID
) -> Outlet:
    if ctx.is_super_admin:
        outlet = await outlets.get_by_id(outlet_id)
    else:
        outlet = await outlets.get(ctx.require_tenant_id(), outlet_id)
    if outlet is None:
        raise EntityNotFound("outlet not found")
    return outlet


async def _load_scoped_instance(
    instances: WhatsappInstanceRepository, ctx: RequestContext, instance_id: UUID
) -> WhatsappInstance:
    if ctx.is_super_admin:
        instance = await instances.get_by_id(instance_id)
    else:
        instance = await instances.get(ctx.require_tenant_id(), instance_id)
    if instance is None:
        raise EntityNotFound("whatsapp instance not found")
    # 15 §2 "R*": an outlet manager sees the number of their own outlet and no other. Outside
    # the assignment is 404, never 403 — the phone→tenant mapping is the most sensitive row in
    # the system and its existence must not be confirmable (AGENTS §7 #3).
    if ctx.role is Role.OUTLET_MANAGER and instance.outlet_id not in ctx.outlet_ids:
        raise EntityNotFound("whatsapp instance not found")
    return instance
