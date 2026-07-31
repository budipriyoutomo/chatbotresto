"""WhatsApp instance endpoints (07 §5) — register, pair, status, list, delete."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

from app.api.deps import (
    get_clock,
    get_current_context,
    get_outlet_repo,
    get_secret_generator,
    get_wa_instance_repo,
    get_webhook_url,
    get_whatsapp_gateway,
)
from app.api.schemas.common import ok, page_meta
from app.api.schemas.whatsapp import (
    PairingCodeRead,
    WhatsappInstanceCreate,
    WhatsappInstanceRead,
    WhatsappInstanceStatusRead,
)
from app.application.context import RequestContext
from app.application.ports.clock import Clock
from app.application.ports.repositories import OutletRepository, WhatsappInstanceRepository
from app.application.ports.security import SecretGenerator
from app.application.ports.whatsapp import WhatsappGateway
from app.application.use_cases.whatsapp.instances import (
    DeleteWhatsappInstance,
    GetWhatsappInstanceStatus,
    ListWhatsappInstances,
    NewWhatsappInstance,
    PairWhatsappInstance,
    RegisterWhatsappInstance,
)

router = APIRouter(prefix="/whatsapp-instances", tags=["whatsapp"])


@router.post("", status_code=201)
async def register_instance(
    payload: WhatsappInstanceCreate,
    ctx: RequestContext = Depends(get_current_context),
    instances: WhatsappInstanceRepository = Depends(get_wa_instance_repo),
    outlets: OutletRepository = Depends(get_outlet_repo),
    gateway: WhatsappGateway = Depends(get_whatsapp_gateway),
    secrets: SecretGenerator = Depends(get_secret_generator),
    clock: Clock = Depends(get_clock),
    webhook_url: str = Depends(get_webhook_url),
) -> dict[str, Any]:
    instance = await RegisterWhatsappInstance(
        instances, outlets, gateway, secrets, clock, webhook_url
    ).execute(
        ctx,
        NewWhatsappInstance(outlet_id=payload.outlet_id, phone_number=payload.phone_number),
    )
    return ok(WhatsappInstanceRead.model_validate(instance))


@router.get("")
async def list_instances(
    ctx: RequestContext = Depends(get_current_context),
    instances: WhatsappInstanceRepository = Depends(get_wa_instance_repo),
    tenant_id: UUID | None = Query(default=None),
    outlet_id: UUID | None = Query(default=None),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
) -> dict[str, Any]:
    items, total = await ListWhatsappInstances(instances).execute(
        ctx, tenant_id, outlet_id, page, per_page
    )
    return ok(
        [WhatsappInstanceRead.model_validate(i) for i in items],
        page_meta(page, per_page, total),
    )


@router.post("/{instance_id}/pair")
async def pair_instance(
    instance_id: UUID,
    ctx: RequestContext = Depends(get_current_context),
    instances: WhatsappInstanceRepository = Depends(get_wa_instance_repo),
    gateway: WhatsappGateway = Depends(get_whatsapp_gateway),
    clock: Clock = Depends(get_clock),
) -> dict[str, Any]:
    code = await PairWhatsappInstance(instances, gateway, clock).execute(ctx, instance_id)
    return ok(PairingCodeRead(qr_code=code.qr_base64, expires_in=code.expires_in))


@router.get("/{instance_id}/status")
async def get_instance_status(
    instance_id: UUID,
    ctx: RequestContext = Depends(get_current_context),
    instances: WhatsappInstanceRepository = Depends(get_wa_instance_repo),
    gateway: WhatsappGateway = Depends(get_whatsapp_gateway),
    clock: Clock = Depends(get_clock),
) -> dict[str, Any]:
    instance = await GetWhatsappInstanceStatus(instances, gateway, clock).execute(ctx, instance_id)
    return ok(WhatsappInstanceStatusRead.model_validate(instance))


@router.delete("/{instance_id}", status_code=204)
async def delete_instance(
    instance_id: UUID,
    ctx: RequestContext = Depends(get_current_context),
    instances: WhatsappInstanceRepository = Depends(get_wa_instance_repo),
    gateway: WhatsappGateway = Depends(get_whatsapp_gateway),
) -> Response:
    await DeleteWhatsappInstance(instances, gateway).execute(ctx, instance_id)
    return Response(status_code=204)
