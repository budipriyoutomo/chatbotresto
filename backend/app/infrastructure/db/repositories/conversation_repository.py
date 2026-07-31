"""SQLAlchemy implementation of ConversationRepository (tenant-scoped, 14 §3)."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.entities.conversation import Conversation
from app.infrastructure.db.models.conversation import ConversationModel


def _to_entity(model: ConversationModel) -> Conversation:
    return Conversation(
        id=model.id,
        tenant_id=model.tenant_id,
        outlet_id=model.outlet_id,
        customer_phone=model.customer_phone,
        customer_name=model.customer_name,
        detected_language=model.detected_language,
        status=model.status,
        last_message_at=model.last_message_at,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


class SqlAlchemyConversationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, conversation: Conversation) -> Conversation:
        model = ConversationModel(
            id=conversation.id,
            tenant_id=conversation.tenant_id,
            outlet_id=conversation.outlet_id,
            customer_phone=conversation.customer_phone,
            customer_name=conversation.customer_name,
            detected_language=conversation.detected_language,
            status=conversation.status,
            last_message_at=conversation.last_message_at,
        )
        self._session.add(model)
        await self._session.flush()
        await self._session.refresh(model)
        return _to_entity(model)

    async def get(self, tenant_id: UUID, conversation_id: UUID) -> Conversation | None:
        stmt = select(ConversationModel).where(
            ConversationModel.id == conversation_id,
            ConversationModel.tenant_id == tenant_id,
        )
        return await self._one_or_none(stmt)

    async def get_by_outlet_and_phone(
        self, tenant_id: UUID, outlet_id: UUID, customer_phone: str
    ) -> Conversation | None:
        stmt = select(ConversationModel).where(
            ConversationModel.tenant_id == tenant_id,
            ConversationModel.outlet_id == outlet_id,
            ConversationModel.customer_phone == customer_phone,
        )
        return await self._one_or_none(stmt)

    async def update(self, tenant_id: UUID, conversation: Conversation) -> Conversation:
        model = await self._session.get(ConversationModel, conversation.id)
        if model is None or model.tenant_id != tenant_id:
            raise ValueError(f"conversation {conversation.id} not found in tenant {tenant_id}")
        model.customer_name = conversation.customer_name
        model.detected_language = conversation.detected_language
        model.status = conversation.status
        if conversation.last_message_at is not None:
            model.last_message_at = conversation.last_message_at
        await self._session.flush()
        await self._session.refresh(model)
        return _to_entity(model)

    async def _one_or_none(self, stmt: Select[tuple[ConversationModel]]) -> Conversation | None:
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        return _to_entity(model) if model is not None else None
