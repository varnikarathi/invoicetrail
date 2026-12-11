"""Redaction of sensitive financial identifiers before remote LLM calls."""

from __future__ import annotations

import re

_CARD_CANDIDATE_RE = re.compile(r"\b(?:\d[ -]?){13,19}\b")
_IBAN_RE = re.compile(r"\b[A-Z]{2}\d{2}[A-Z0-9]{10,30}\b")
_ACCOUNT_RE = re.compile(
    r"\b(?:Account|Acct|Routing|Sort\s*Code)\s*(?:#|No\.?|Number)?[:\s]*(\d[\d -]{5,17}\d)\b",
    re.IGNORECASE,
)
_LONG_DIGITS_RE = re.compile(r"\b\d{9,}\b")


def luhn_check(digits: str) -> bool:
    """Return True if a digit string passes the Luhn checksum."""
    if not digits.isdigit() or not (13 <= len(digits) <= 19):
        return False
    total = 0
    reverse_digits = digits[::-1]
    for idx, ch in enumerate(reverse_digits):
        n = int(ch)
        if idx % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


def redact_sensitive_text(text: str) -> str:
    """Redact Luhn-valid card numbers, IBANs, account numbers, and long digit strings."""

    def _replace_card(match: re.Match[str]) -> str:
        raw = match.group(0)
        digits = re.sub(r"[ -]", "", raw)
        if luhn_check(digits):
            return "[REDACTED_CARD]"
        return raw

    result = _CARD_CANDIDATE_RE.sub(_replace_card, text)
    result = _IBAN_RE.sub("[REDACTED_IBAN]", result)
    result = _ACCOUNT_RE.sub(
        lambda m: m.group(0).replace(m.group(1), "[REDACTED_ACCOUNT]"), result
    )
    result = _LONG_DIGITS_RE.sub("[REDACTED_DIGITS]", result)
    return result
