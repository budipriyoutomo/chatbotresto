"""SQLAlchemy declarative base. All ORM models inherit from this single metadata."""

from __future__ import annotations

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass
