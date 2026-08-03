"""Conversation endpoints (E4-S2, 07 §6). Read-only: no POST/PATCH/DELETE exists here."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.deps import (
    get_conversation_repo,
    get_current_context,
    get_message_repo,
    get_outlet_repo,
)
from app.api.schemas.common import ok, page_meta
from app.api.schemas.conversation import ConversationRead, MessageRead
from app.application.context import RequestContext
from app.application.ports.repositories import (
    ConversationFilters,
    ConversationRepository,
    MessageRepository,
    OutletRepository,
)
from app.application.use_cases.messaging.conversations import (
    GetConversation,
    ListConversationMessages,
    ListConversations,
)

router = APIRouter(prefix="/conversations", tags=["conversations"])


@router.get("")
async def list_conversations(
    ctx: RequestContext = Depends(get_current_context),
    conversations: ConversationRepository = Depends(get_conversation_repo),
    outlets: OutletRepository = Depends(get_outlet_repo),
    tenant_id: UUID | None = Query(default=None),
    outlet_id: UUID | None = Query(default=None),
    status: str | None = Query(default=None),
    q: str | None = Query(default=None),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
) -> dict[str, Any]:
    items, total = await ListConversations(conversations, outlets).execute(
        ctx,
        tenant_id,
        ConversationFilters(outlet_id=outlet_id, status=status, search=q),
        page,
        per_page,
    )
    return ok([ConversationRead.model_validate(c) for c in items], page_meta(page, per_page, total))


@router.get("/{conversation_id}")
async def get_conversation(
    conversation_id: UUID,
    ctx: RequestContext = Depends(get_current_context),
    conversations: ConversationRepository = Depends(get_conversation_repo),
    outlets: OutletRepository = Depends(get_outlet_repo),
) -> dict[str, Any]:
    conversation = await GetConversation(conversations, outlets).execute(ctx, conversation_id)
    return ok(ConversationRead.model_validate(conversation))


@router.get("/{conversation_id}/messages")
async def list_messages(
    conversation_id: UUID,
    ctx: RequestContext = Depends(get_current_context),
    conversations: ConversationRepository = Depends(get_conversation_repo),
    messages: MessageRepository = Depends(get_message_repo),
    outlets: OutletRepository = Depends(get_outlet_repo),
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=200),
) -> dict[str, Any]:
    items, total = await ListConversationMessages(conversations, messages, outlets).execute(
        ctx, conversation_id, page, per_page
    )
    return ok([MessageRead.model_validate(m) for m in items], page_meta(page, per_page, total))
