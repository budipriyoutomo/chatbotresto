"""All ORM models. Importing this package registers every table on Base.metadata."""

from app.infrastructure.db.base import Base
from app.infrastructure.db.models.catalog import (
    FaqModel,
    KnowledgeDocumentModel,
    MenuModel,
    PromotionModel,
)
from app.infrastructure.db.models.conversation import ConversationModel, MessageModel
from app.infrastructure.db.models.identity import (
    UserBrandAssignment,
    UserModel,
    UserOutletAssignment,
)
from app.infrastructure.db.models.organization import BrandModel, OutletModel, TenantModel
from app.infrastructure.db.models.whatsapp import WhatsappInstanceModel

__all__ = [
    "Base",
    "BrandModel",
    "ConversationModel",
    "FaqModel",
    "KnowledgeDocumentModel",
    "MenuModel",
    "MessageModel",
    "OutletModel",
    "PromotionModel",
    "TenantModel",
    "UserBrandAssignment",
    "UserModel",
    "UserOutletAssignment",
    "WhatsappInstanceModel",
]
