"""SQLAlchemy implementation of ConversationRepository (tenant-scoped, 14 §3)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import Select, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.ports.repositories import ConversationFilters
from app.domain.entities.conversation import Conversation
from app.infrastructure.db.models.conversation import ConversationModel, MessageModel
from app.infrastructure.db.repositories.menu_repository import like_escape

# The class below defines a method named `list`, which shadows the builtin inside class-scope
# annotations. Aliasing it here keeps `list_for_anonymization`'s return type resolvable.
ConversationRows = list[Conversation]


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
        anonymized_at=model.anonymized_at,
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

    async def list(
        self,
        tenant_id: UUID,
        filters: ConversationFilters,
        limit: int,
        offset: int,
        *,
        only_outlet_ids: frozenset[UUID] | None = None,
    ) -> tuple[list[Conversation], int]:
        conds = [ConversationModel.tenant_id == tenant_id]
        if filters.outlet_id is not None:
            conds.append(ConversationModel.outlet_id == filters.outlet_id)
        if filters.status is not None:
            conds.append(ConversationModel.status == filters.status)
        if filters.search:
            # Escape the LIKE wildcards so a search for "%" cannot widen its own query —
            # the same guard the menu search uses (E3-S1).
            pattern = f"%{like_escape(filters.search)}%"
            conds.append(
                or_(
                    ConversationModel.customer_phone.ilike(pattern, escape="\\"),
                    ConversationModel.customer_name.ilike(pattern, escape="\\"),
                )
            )
        # An empty set matches nothing on purpose (see BrandRepository.list).
        if only_outlet_ids is not None:
            conds.append(ConversationModel.outlet_id.in_(only_outlet_ids))

        total = (
            await self._session.execute(
                select(func.count()).select_from(ConversationModel).where(*conds)
            )
        ).scalar_one()
        stmt = (
            select(ConversationModel)
            .where(*conds)
            # 07 §6: most recently active thread first — what an operator wants to see.
            .order_by(ConversationModel.last_message_at.desc().nullslast())
            .limit(limit)
            .offset(offset)
        )
        rows = (await self._session.execute(stmt)).scalars().all()
        return [_to_entity(m) for m in rows], int(total)

    async def list_for_anonymization(self, cutoff: datetime, limit: int) -> ConversationRows:
        stmt = (
            select(ConversationModel)
            .where(
                ConversationModel.anonymized_at.is_(None),
                ConversationModel.last_message_at < cutoff,
            )
            .order_by(ConversationModel.last_message_at)
            .limit(limit)
        )
        rows = (await self._session.execute(stmt)).scalars().all()
        return [_to_entity(m) for m in rows]

    async def anonymize(self, conversation: Conversation) -> None:
        """Strip the thread's identifiers and blank its message bodies in one unit.

        The bodies go too: an anonymous thread whose messages still read "nama saya Andi,
        alamat saya ..." is not anonymous. Direction, timestamps, and the AI metadata stay, so
        every analytics figure over that period keeps working.
        """
        model = await self._session.get(ConversationModel, conversation.id)
        if model is None:  # pragma: no cover - the job just read it
            return
        model.customer_phone = conversation.customer_phone
        model.customer_name = None
        model.anonymized_at = conversation.anonymized_at
        await self._session.execute(
            update(MessageModel)
            .where(MessageModel.conversation_id == conversation.id)
            .values(content="")
        )
        await self._session.flush()
