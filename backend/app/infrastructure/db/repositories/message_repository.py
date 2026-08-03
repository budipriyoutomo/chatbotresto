"""SQLAlchemy implementation of MessageRepository.

``exists_by_wa_message_id`` is the webhook idempotency guard; the UNIQUE constraint on the
column is the backstop against a concurrent duplicate slipping past the check.
"""

from __future__ import annotations

from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.entities.message import Message
from app.domain.value_objects.message_direction import MessageDirection
from app.infrastructure.db.models.conversation import MessageModel


def _to_entity(model: MessageModel) -> Message:
    return Message(
        id=model.id,
        conversation_id=model.conversation_id,
        tenant_id=model.tenant_id,
        direction=MessageDirection(model.direction),
        content=model.content,
        message_type=model.message_type,
        wa_message_id=model.wa_message_id,
        ai_model=model.ai_model,
        ai_latency_ms=model.ai_latency_ms,
        declined_to_answer=model.declined_to_answer,
        created_at=model.created_at,
    )


class SqlAlchemyMessageRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, message: Message) -> Message:
        model = MessageModel(
            id=message.id,
            conversation_id=message.conversation_id,
            tenant_id=message.tenant_id,
            direction=message.direction.value,
            content=message.content,
            message_type=message.message_type,
            wa_message_id=message.wa_message_id,
            ai_model=message.ai_model,
            ai_latency_ms=message.ai_latency_ms,
            declined_to_answer=message.declined_to_answer,
        )
        self._session.add(model)
        await self._session.flush()
        await self._session.refresh(model)
        return _to_entity(model)

    async def exists_by_wa_message_id(self, wa_message_id: str) -> bool:
        stmt = (
            select(func.count())
            .select_from(MessageModel)
            .where(MessageModel.wa_message_id == wa_message_id)
        )
        return bool((await self._session.execute(stmt)).scalar_one())

    async def list_recent(
        self, tenant_id: UUID, conversation_id: UUID, limit: int
    ) -> Sequence[Message]:
        # Newest-first with a LIMIT, then reversed: the AI prompt wants them chronological.
        stmt = (
            select(MessageModel)
            .where(
                MessageModel.tenant_id == tenant_id,
                MessageModel.conversation_id == conversation_id,
            )
            .order_by(MessageModel.created_at.desc(), MessageModel.id.desc())
            .limit(limit)
        )
        rows = (await self._session.execute(stmt)).scalars().all()
        return [_to_entity(m) for m in reversed(rows)]

    async def list_for_conversation(
        self, tenant_id: UUID, conversation_id: UUID, limit: int, offset: int
    ) -> tuple[list[Message], int]:
        conds = [
            MessageModel.tenant_id == tenant_id,
            MessageModel.conversation_id == conversation_id,
        ]
        total = (
            await self._session.execute(
                select(func.count()).select_from(MessageModel).where(*conds)
            )
        ).scalar_one()
        stmt = (
            select(MessageModel)
            .where(*conds)
            # Oldest first: a transcript is read forwards, unlike the thread list (07 §6).
            .order_by(MessageModel.created_at.asc())
            .limit(limit)
            .offset(offset)
        )
        rows = (await self._session.execute(stmt)).scalars().all()
        return [_to_entity(m) for m in rows], int(total)
