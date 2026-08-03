"""E4-S2: read-only browsing of conversations and their messages (07 §6, 15 §2).

Read-only on purpose: replying by hand belongs to the handoff feature (02-PRD F13), which is
not in the MVP. There is deliberately no write use case here for someone to reach for.

Scope has one wrinkle the other resources do not have. A conversation carries an ``outlet_id``
but no ``brand_id``, while a brand manager's assignment is a set of *brands* — so their visible
outlets have to be resolved first. Doing that lookup here, rather than denormalising a brand
column onto the thread, keeps the assignment the single source of truth: revoke a brand and the
next request already sees less.
"""

from __future__ import annotations

from uuid import UUID

from app.application.context import RequestContext
from app.application.ports.repositories import (
    ConversationFilters,
    ConversationRepository,
    MessageRepository,
    OutletRepository,
)
from app.domain.entities.conversation import Conversation
from app.domain.entities.message import Message
from app.domain.errors import DomainValidationError, EntityNotFound
from app.domain.value_objects.role import Role

# A brand manager's outlets are resolved with one bounded query; a tenant with more outlets
# than this in a single brand is well beyond anything the MVP targets (02-PRD §5).
MAX_ASSIGNED_OUTLETS = 500


async def _visible_outlet_ids(
    outlets: OutletRepository, ctx: RequestContext, tenant_id: UUID
) -> frozenset[UUID] | None:
    """Which outlets this caller may see threads for; None means "no narrowing" (15 §2)."""
    if ctx.role is Role.OUTLET_MANAGER:
        return ctx.outlet_ids
    if ctx.role is Role.BRAND_MANAGER:
        rows, _ = await outlets.list(
            tenant_id,
            None,
            limit=MAX_ASSIGNED_OUTLETS,
            offset=0,
            only_brand_ids=ctx.brand_ids,
        )
        return frozenset(o.id for o in rows)
    return None


def _tenant_scope(ctx: RequestContext, tenant_id: UUID | None) -> UUID:
    if not ctx.is_super_admin:
        return ctx.require_tenant_id()
    if tenant_id is None:
        raise DomainValidationError("super_admin must specify tenant_id to list conversations")
    return tenant_id


class ListConversations:
    def __init__(self, conversations: ConversationRepository, outlets: OutletRepository) -> None:
        self._conversations = conversations
        self._outlets = outlets

    async def execute(
        self,
        ctx: RequestContext,
        tenant_id: UUID | None,
        filters: ConversationFilters,
        page: int,
        per_page: int,
    ) -> tuple[list[Conversation], int]:
        scope = _tenant_scope(ctx, tenant_id)
        return await self._conversations.list(
            scope,
            filters,
            limit=per_page,
            offset=(page - 1) * per_page,
            only_outlet_ids=await _visible_outlet_ids(self._outlets, ctx, scope),
        )


class GetConversation:
    def __init__(self, conversations: ConversationRepository, outlets: OutletRepository) -> None:
        self._conversations = conversations
        self._outlets = outlets

    async def execute(self, ctx: RequestContext, conversation_id: UUID) -> Conversation:
        return await _load_scoped(self._conversations, self._outlets, ctx, conversation_id)


class ListConversationMessages:
    def __init__(
        self,
        conversations: ConversationRepository,
        messages: MessageRepository,
        outlets: OutletRepository,
    ) -> None:
        self._conversations = conversations
        self._messages = messages
        self._outlets = outlets

    async def execute(
        self, ctx: RequestContext, conversation_id: UUID, page: int, per_page: int
    ) -> tuple[list[Message], int]:
        # Load the thread first: it is what proves the caller may read these messages at all.
        conversation = await _load_scoped(self._conversations, self._outlets, ctx, conversation_id)
        return await self._messages.list_for_conversation(
            conversation.tenant_id,
            conversation.id,
            limit=per_page,
            offset=(page - 1) * per_page,
        )


async def _load_scoped(
    conversations: ConversationRepository,
    outlets: OutletRepository,
    ctx: RequestContext,
    conversation_id: UUID,
) -> Conversation:
    if ctx.is_super_admin:
        raise DomainValidationError("super_admin must read conversations within a tenant")
    tenant_id = ctx.require_tenant_id()
    conversation = await conversations.get(tenant_id, conversation_id)
    if conversation is None:
        raise EntityNotFound("conversation not found")
    visible = await _visible_outlet_ids(outlets, ctx, tenant_id)
    if visible is not None and conversation.outlet_id not in visible:
        # Inside the tenant but outside the assignment: 404, never 403 (07 §1).
        raise EntityNotFound("conversation not found")
    return conversation
