"""E5-S1: assemble the DATA OUTLET block the AI is allowed to answer from (12 §2.2).

This is the anti-hallucination boundary: whatever is not in here, the model must say it does not
know (12 §1). Two rules therefore hold without exception:

* only the served outlet's data enters — brand defaults plus that outlet's own rows, never
  another outlet's or another tenant's (14 §2, AGENTS.md §6);
* brand→outlet overrides are resolved *before* serialisation, so the model never sees two
  versions of the same item and has to pick (14 §5).

Sold-out items stay in the block, labelled — the model can only answer "sedang habis" if it can
see the item at all (12 §2.2).

Everything rendered here except the structure itself is text a tenant user typed, so the block
boundary is neutralised inside it (E5-S6, 12 §1.5). A tenant may of course set their own prices;
forging ``=== AKHIR DATA OUTLET ===`` so the rest of a description reads as system rules is a
different thing, and that is what the escaping stops.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from app.application.ports.clock import Clock
from app.application.ports.repositories import (
    BrandRepository,
    FaqRepository,
    MenuRepository,
    OutletRepository,
    PromotionRepository,
)
from app.domain.entities.faq import Faq
from app.domain.entities.menu_item import MenuItem
from app.domain.entities.promotion import Promotion
from app.domain.errors import EntityNotFound
from app.domain.services.catalog_resolution import resolve_overrides
from app.domain.services.prompt_safety import neutralise_block_markers
from app.domain.value_objects.opening_hours import DAYS

HEADER = "=== DATA OUTLET (satu-satunya sumber kebenaran) ==="
FOOTER = "=== AKHIR DATA OUTLET ==="
EMPTY = "(tidak ada data)"
UNCATEGORISED = "Tanpa kategori"


@dataclass(frozen=True)
class OutletProfile:
    name: str
    brand_name: str
    address: str | None
    phone: str | None
    opening_hours: dict[str, Any]
    timezone: str


@dataclass(frozen=True)
class OutletContext:
    """The resolved, outlet-local view of the catalog, plus the local clock reading."""

    profile: OutletProfile
    menu: list[MenuItem]
    promotions: list[Promotion]
    faqs: list[Faq]
    now_local: datetime

    def render(self) -> str:
        lines = [*self._profile_lines(), *self._menu_lines()]
        lines += [*self._promo_lines(), *self._faq_lines()]
        # Escape the whole body in one pass rather than field by field: nothing inside it may
        # legitimately contain `===`, and a new field added later is covered automatically.
        return "\n".join([HEADER, neutralise_block_markers("\n".join(lines)), FOOTER])

    def _profile_lines(self) -> list[str]:
        lines = [
            "[PROFIL]",
            f"nama: {self.profile.name} ({self.profile.brand_name})",
            f"alamat: {self.profile.address or '-'}",
            f"telepon: {self.profile.phone or '-'}",
            f"timezone: {self.profile.timezone}",
            "jam buka:",
        ]
        for day in DAYS:
            ranges = self.profile.opening_hours.get(day) or []
            hours = ", ".join(f"{r['open']}-{r['close']}" for r in ranges) if ranges else "tutup"
            lines.append(f"- {day}: {hours}")
        return lines

    def _menu_lines(self) -> list[str]:
        lines = ["[MENU]"]
        if not self.menu:
            return [*lines, EMPTY]
        by_category: dict[str, list[MenuItem]] = {}
        for item in self.menu:
            by_category.setdefault(item.category or UNCATEGORISED, []).append(item)
        for category, items in by_category.items():
            lines.append(f"# {category}")
            for item in items:
                availability = "tersedia" if item.is_available else "sedang habis"
                parts = [
                    item.name,
                    f"{item.price.currency} {item.price.amount:.2f}",
                    availability,
                ]
                if item.description:
                    parts.append(item.description)
                lines.append(f"- {' | '.join(parts)}")
        return lines

    def _promo_lines(self) -> list[str]:
        lines = ["[PROMO AKTIF]"]
        if not self.promotions:
            return [*lines, EMPTY]
        for promo in self.promotions:
            parts = [promo.title, self._period(promo), promo.description]
            if promo.terms:
                parts.append(f"syarat: {promo.terms}")
            lines.append(f"- {' | '.join(parts)}")
        return lines

    def _faq_lines(self) -> list[str]:
        lines = ["[FAQ]"]
        if not self.faqs:
            return [*lines, EMPTY]
        for faq in self.faqs:
            lines.append(f"- T: {faq.question}")
            lines.append(f"  J: {faq.answer}")
        return lines

    def _period(self, promo: Promotion) -> str:
        """Promo window in the outlet's local time — the customer reads it as their own clock."""
        tz = ZoneInfo(self.profile.timezone)
        starts = promo.starts_at.astimezone(tz).strftime("%Y-%m-%d %H:%M")
        if promo.ends_at is None:
            return f"{starts} s/d tanpa batas"
        return f"{starts} s/d {promo.ends_at.astimezone(tz).strftime('%Y-%m-%d %H:%M')}"


class BuildOutletContext:
    def __init__(
        self,
        outlets: OutletRepository,
        brands: BrandRepository,
        menus: MenuRepository,
        faqs: FaqRepository,
        promotions: PromotionRepository,
        clock: Clock,
    ) -> None:
        self._outlets = outlets
        self._brands = brands
        self._menus = menus
        self._faqs = faqs
        self._promotions = promotions
        self._clock = clock

    async def execute(self, tenant_id: UUID, outlet_id: UUID) -> OutletContext:
        outlet = await self._outlets.get(tenant_id, outlet_id)
        if outlet is None:
            raise EntityNotFound("outlet not found")
        brand = await self._brands.get(tenant_id, outlet.brand_id)
        if brand is None:  # pragma: no cover - a live outlet always has its brand
            raise EntityNotFound("brand not found")

        menu_rows = await self._menus.list_for_outlet(tenant_id, brand.id, outlet.id)
        faq_rows = await self._faqs.list_for_outlet(tenant_id, brand.id, outlet.id)
        promo_rows = await self._promotions.list_for_outlet(tenant_id, brand.id, outlet.id)

        now = self._clock.now()
        # Resolve overrides first, then filter: an outlet row that switches an entry off must be
        # able to hide the brand default it replaces.
        faqs = [
            f for f in resolve_overrides(faq_rows, outlet.id, lambda f: f.question) if f.is_active
        ]
        promotions = [
            p
            for p in resolve_overrides(promo_rows, outlet.id, lambda p: p.title)
            if p.is_running_at(now)
        ]
        return OutletContext(
            profile=OutletProfile(
                name=outlet.name,
                brand_name=brand.name,
                address=outlet.address,
                phone=outlet.phone,
                opening_hours=dict(outlet.opening_hours),
                timezone=outlet.timezone,
            ),
            menu=resolve_overrides(menu_rows, outlet.id, lambda m: m.name),
            promotions=promotions,
            faqs=faqs,
            now_local=now.astimezone(ZoneInfo(outlet.timezone)),
        )
