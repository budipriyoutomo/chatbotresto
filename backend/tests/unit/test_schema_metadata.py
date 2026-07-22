"""E1-S2: guard that every ERD table is registered on Base.metadata (catches missing models)."""

from __future__ import annotations

from app.infrastructure.db.models import Base

EXPECTED_TABLES = {
    "tenants",
    "brands",
    "outlets",
    "users",
    "user_brand_assignments",
    "user_outlet_assignments",
    "whatsapp_instances",
    "menus",
    "faqs",
    "promotions",
    "knowledge_documents",
    "conversations",
    "messages",
}


def test_all_erd_tables_registered() -> None:
    assert set(Base.metadata.tables) == EXPECTED_TABLES
