"""Brand → outlet inheritance for menus/FAQs/promotions (14-Multi-Tenant-Design.md §5).

A bug here means the AI answers with another branch's data, so the rule lives in the domain
with its own tests rather than inside a query: rows are resolved *after* they are read, and
never across outlets.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Protocol
from uuid import UUID


class OutletScoped(Protocol):
    outlet_id: UUID | None


def resolve_overrides[T: OutletScoped](
    rows: Iterable[T], outlet_id: UUID, key: Callable[[T], str]
) -> list[T]:
    """Return the effective rows for ``outlet_id``: brand defaults plus outlet locals.

    Where an outlet row shares its ``key`` (menu name, FAQ question, promo title) with a brand
    default, the outlet row wins and takes the brand row's position. Rows belonging to another
    outlet are dropped defensively — the caller's query should already exclude them.
    """
    resolved: dict[str, T] = {}
    for row in rows:
        if row.outlet_id is not None and row.outlet_id != outlet_id:
            continue
        slot = key(row).strip().casefold()
        if slot in resolved and row.outlet_id is None:
            continue  # an outlet row already claimed this slot
        resolved[slot] = row
    return list(resolved.values())
