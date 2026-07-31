"""SQLAlchemy implementation of WhatsappInstanceRepository.

Tenant-scoped like every other repository (14 §3); ``wuzapi_token`` is encrypted on write and
decrypted on read so the plaintext never reaches a column, a log line, or a backup dump.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from sqlalchemy import Select, func, or_, select
from sqlalchemy import delete as sql_delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.entities.whatsapp_instance import WhatsappInstance
from app.domain.value_objects.whatsapp_status import WhatsappStatus
from app.infrastructure.db.models.whatsapp import WhatsappInstanceModel
from app.infrastructure.security.cipher import Cipher


class SqlAlchemyWhatsappInstanceRepository:
    def __init__(self, session: AsyncSession, cipher: Cipher) -> None:
        self._session = session
        self._cipher = cipher

    def _to_entity(self, model: WhatsappInstanceModel) -> WhatsappInstance:
        return WhatsappInstance(
            id=model.id,
            tenant_id=model.tenant_id,
            outlet_id=model.outlet_id,
            phone_number=model.phone_number,
            wuzapi_instance_id=model.wuzapi_instance_id,
            wuzapi_token=self._cipher.decrypt(model.wuzapi_token),
            webhook_secret=model.webhook_secret,
            status=WhatsappStatus.from_gateway(model.status),
            last_connected_at=model.last_connected_at,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    async def add(self, instance: WhatsappInstance) -> WhatsappInstance:
        model = WhatsappInstanceModel(
            id=instance.id,
            tenant_id=instance.tenant_id,
            outlet_id=instance.outlet_id,
            phone_number=instance.phone_number,
            wuzapi_instance_id=instance.wuzapi_instance_id,
            wuzapi_token=self._cipher.encrypt(instance.wuzapi_token),
            webhook_secret=instance.webhook_secret,
            status=instance.status.value,
            last_connected_at=instance.last_connected_at,
        )
        self._session.add(model)
        await self._session.flush()
        await self._session.refresh(model)
        return self._to_entity(model)

    async def get(self, tenant_id: UUID, instance_id: UUID) -> WhatsappInstance | None:
        stmt = select(WhatsappInstanceModel).where(
            WhatsappInstanceModel.id == instance_id,
            WhatsappInstanceModel.tenant_id == tenant_id,
        )
        return await self._one_or_none(stmt)

    async def get_by_id(self, instance_id: UUID) -> WhatsappInstance | None:
        stmt = select(WhatsappInstanceModel).where(WhatsappInstanceModel.id == instance_id)
        return await self._one_or_none(stmt)

    async def get_by_outlet(self, outlet_id: UUID) -> WhatsappInstance | None:
        stmt = select(WhatsappInstanceModel).where(WhatsappInstanceModel.outlet_id == outlet_id)
        return await self._one_or_none(stmt)

    async def get_by_phone_number(self, phone_number: str) -> WhatsappInstance | None:
        stmt = select(WhatsappInstanceModel).where(
            WhatsappInstanceModel.phone_number == phone_number
        )
        return await self._one_or_none(stmt)

    async def get_by_wuzapi_instance_id(self, wuzapi_instance_id: str) -> WhatsappInstance | None:
        stmt = select(WhatsappInstanceModel).where(
            WhatsappInstanceModel.wuzapi_instance_id == wuzapi_instance_id
        )
        return await self._one_or_none(stmt)

    async def list(
        self, tenant_id: UUID, outlet_id: UUID | None, limit: int, offset: int
    ) -> tuple[list[WhatsappInstance], int]:
        conds = [WhatsappInstanceModel.tenant_id == tenant_id]
        if outlet_id is not None:
            conds.append(WhatsappInstanceModel.outlet_id == outlet_id)
        total = (
            await self._session.execute(
                select(func.count()).select_from(WhatsappInstanceModel).where(*conds)
            )
        ).scalar_one()
        stmt = (
            select(WhatsappInstanceModel)
            .where(*conds)
            .order_by(WhatsappInstanceModel.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        rows = (await self._session.execute(stmt)).scalars().all()
        return [self._to_entity(m) for m in rows], total

    async def list_disconnected_before(self, cutoff: datetime) -> Sequence[WhatsappInstance]:
        stmt = select(WhatsappInstanceModel).where(
            WhatsappInstanceModel.status != WhatsappStatus.CONNECTED.value,
            or_(
                WhatsappInstanceModel.last_connected_at.is_(None),
                WhatsappInstanceModel.last_connected_at < cutoff,
            ),
        )
        rows = (await self._session.execute(stmt)).scalars().all()
        return [self._to_entity(m) for m in rows]

    async def update(self, tenant_id: UUID, instance: WhatsappInstance) -> WhatsappInstance:
        model = await self._session.get(WhatsappInstanceModel, instance.id)
        if model is None or model.tenant_id != tenant_id:
            raise ValueError(f"whatsapp instance {instance.id} not found in tenant {tenant_id}")
        model.phone_number = instance.phone_number
        model.wuzapi_instance_id = instance.wuzapi_instance_id
        model.wuzapi_token = self._cipher.encrypt(instance.wuzapi_token)
        model.webhook_secret = instance.webhook_secret
        model.status = instance.status.value
        model.last_connected_at = instance.last_connected_at
        await self._session.flush()
        await self._session.refresh(model)
        return self._to_entity(model)

    async def delete(self, tenant_id: UUID, instance_id: UUID) -> None:
        """Hard delete — ``whatsapp_instances`` carries no soft-delete column (06 §3.5), and a
        released number must free its UNIQUE slot so the outlet can be re-registered."""
        await self._session.execute(
            sql_delete(WhatsappInstanceModel).where(
                WhatsappInstanceModel.id == instance_id,
                WhatsappInstanceModel.tenant_id == tenant_id,
            )
        )
        await self._session.flush()

    async def _one_or_none(
        self, stmt: Select[tuple[WhatsappInstanceModel]]
    ) -> WhatsappInstance | None:
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        return self._to_entity(model) if model is not None else None
