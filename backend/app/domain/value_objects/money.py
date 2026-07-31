"""Money value object — menu prices (06-ERD.md §3.6: NUMERIC(12,2) + VARCHAR(3) currency)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal

from app.domain.errors import DomainValidationError

_CURRENCY_RE = re.compile(r"^[A-Z]{3}$")
DEFAULT_CURRENCY = "IDR"


@dataclass(frozen=True)
class Money:
    """A non-negative amount with an ISO-4217-shaped currency code.

    The column is NUMERIC(12,2), so anything finer than two decimals would be silently rounded
    by Postgres — a price the operator never typed. It is rejected here instead.
    """

    amount: Decimal
    currency: str = DEFAULT_CURRENCY

    def __post_init__(self) -> None:
        currency = self.currency.upper()
        if not _CURRENCY_RE.fullmatch(currency):
            raise DomainValidationError(
                f"Invalid currency code: {self.currency!r} — expected 3 letters, e.g. 'IDR'"
            )
        object.__setattr__(self, "currency", currency)
        if not self.amount.is_finite():
            raise DomainValidationError(f"Price must be a finite number: {self.amount}")
        if self.amount < 0:
            raise DomainValidationError(f"Price cannot be negative: {self.amount}")
        exponent = self.amount.as_tuple().exponent
        if isinstance(exponent, int) and exponent < -2:
            raise DomainValidationError(f"Price supports at most 2 decimals: {self.amount}")
