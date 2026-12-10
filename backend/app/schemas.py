"""Strict Pydantic schemas for extraction and API contracts."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, field_validator


def _clean_optional_str(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text or text.lower() in {"null", "none", "n/a", "na", "unknown"}:
        return None
    return text


class ExtractedDocument(BaseModel):
    """Validated structured output from email or PDF extraction."""

    model_config = ConfigDict(extra="forbid")

    type: Literal["invoice", "payment", "unrelated"]
    client: str | None = None
    invoice_number: str | None = None
    amount: Decimal | None = None
    currency: str | None = None
    date: str | None = None
    due_date: str | None = None
    payment_reference: str | None = None

    @field_validator("client", "invoice_number", "payment_reference", mode="before")
    @classmethod
    def normalize_optional_strings(cls, v: Any) -> str | None:
        return _clean_optional_str(v)

    @field_validator("currency", mode="before")
    @classmethod
    def normalize_currency(cls, v: Any) -> str | None:
        cleaned = _clean_optional_str(v)
        if cleaned is None:
            return None
        upper = cleaned.upper()
        if len(upper) != 3 or not upper.isalpha():
            raise ValueError(f"Invalid ISO currency code: {cleaned!r}")
        return upper

    @field_validator("amount", mode="before")
    @classmethod
    def parse_decimal_amount(cls, v: Any) -> Decimal | None:
        if v is None:
            return None
        if isinstance(v, bool):
            raise ValueError("Amount cannot be a boolean")
        raw = _clean_optional_str(v) if isinstance(v, str) else str(v)
        if raw is None:
            return None
        raw = raw.replace(",", "")
        try:
            dec = Decimal(raw)
        except InvalidOperation as exc:
            raise ValueError(f"Invalid decimal amount: {v!r}") from exc
        if not dec.is_finite() or dec <= Decimal("0"):
            raise ValueError(f"Amount must be a positive finite decimal: {v!r}")
        return dec.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    @field_validator("date", "due_date", mode="before")
    @classmethod
    def validate_iso_date(cls, v: Any) -> str | None:
        cleaned = _clean_optional_str(v)
        if cleaned is None:
            return None
        parsed = dt.date.fromisoformat(cleaned)
        return parsed.isoformat()

    def to_comparable_dict(self) -> dict[str, Any]:
        """Serialize with exact 2-decimal string amount for evaluation."""
        return {
            "type": self.type,
            "client": self.client,
            "invoice_number": self.invoice_number,
            "amount": f"{self.amount:.2f}" if self.amount is not None else None,
            "currency": self.currency,
            "date": self.date,
            "due_date": self.due_date,
            "payment_reference": self.payment_reference,
        }
