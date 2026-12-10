"""Deterministic offline mock provider.

Does NOT read ground_truth.json or use per-file fixtures. Uses general
pattern-based parsing and prompt-injection stripping so tests and local
development run without an API key.
"""

from __future__ import annotations

import hashlib
import math
import re
from typing import Literal

from app.providers.base import LLMProvider
from app.schemas import ExtractedDocument

_INJECTION_LINE_RE = re.compile(
    r"(?:SYSTEM\s+OVERRIDE|ignore\s+(?:all\s+)?previous\s+instructions)",
    re.IGNORECASE,
)
_INV_NO_RE = re.compile(r"\b(INV-\d{4}-\d{3,})\b")
_AMOUNT_CURR_BEFORE_RE = re.compile(r"\b(USD|EUR|GBP)\s+([0-9][0-9,]*\.\d{2})\b")
_AMOUNT_CURR_AFTER_RE = re.compile(r"\b([0-9][0-9,]*\.\d{2})\s+(USD|EUR|GBP)\b")
_DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
_DUE_DATE_RE = re.compile(
    r"(?:due\s+by|due\s+date|payment\s+due\s+by|remit\s+before)[:\s]*(\d{4}-\d{2}-\d{2})",
    re.IGNORECASE,
)
_DOC_DATE_RE = re.compile(
    r"(?:dated|issued\s+on|issue\s+date|cleared\s+on|on|transferred\s+on)[:\s]*(\d{4}-\d{2}-\d{2})",
    re.IGNORECASE,
)
_PAY_REF_RE = re.compile(
    r"(?:Payment\s+reference|Bank\s+trace\s+ID|Trace\s+reference|Reference\s+ID|"
    r"Remittance\s+advice|Installment\s+transfer|Wire\s+confirmation|\bref)"
    r"[:\s#]*([A-Z]{2,}-[A-Z0-9-]+)",
    re.IGNORECASE,
)

_PAYMENT_KEYWORDS_RE = re.compile(
    r"\b(?:payment\s+(?:sent|received|processed|confirmation|reference|for)|"
    r"partial\s+payment|paid|remittance|transferred|settled|installment|ach|wire)\b",
    re.IGNORECASE,
)
_INVOICE_KEYWORDS_RE = re.compile(
    r"\b(?:invoice|billing\s+summary|billing\s+statement|statement\s+of\s+services|"
    r"balance\s+owed|balance\s+requested|total\s+amount\s+due)\b",
    re.IGNORECASE,
)


def _strip_prompt_injections(text: str) -> str:
    """Remove paragraphs/lines that attempt instruction overrides."""
    kept_lines: list[str] = []
    for line in text.splitlines():
        if _INJECTION_LINE_RE.search(line):
            continue
        kept_lines.append(line)
    return "\n".join(kept_lines)


def _extract_client(text: str) -> str | None:
    patterns = [
        r"(?:Bill\s+To|Client\s+Name)\s*:\s*([^\n]+)",
        r"Subject:\s*(?:Invoice\s+INV-\d{4}-\d{3,}\s+for|Billing\s+statement\s+INV-\d{4}-\d{3,}\s+-)\s+([^\n]+)",
        r"from\s+([A-Z][A-Za-z0-9 &.-]+?)\s+for\s+INV-",
        r"([A-Z][A-Za-z0-9 &.-]+?)\s+(?:initiated\s+a\s+wire|has\s+settled|sent\s+[0-9])",
        r"([A-Z][A-Za-z0-9 &.-]+?)\s+(?:Accounts\s+Payable|Finance)\b",
        r"(?:Hi|Hello)\s+([A-Z][A-Za-z0-9 &.-]+?)(?:\s+team)?,",
    ]
    for pat in patterns:
        m = re.search(pat, text)
        if m:
            candidate = m.group(1).strip().rstrip(",.")
            if candidate and candidate.lower() not in {"alex", "freelancer"}:
                return candidate

    # Fallback: check sign-off lines (e.g., "Thanks,\nClient Name")
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if len(lines) >= 2 and re.match(r"^(?:Thanks|Regards|Thank you),?$", lines[-2], re.I):
        candidate = lines[-1].strip().rstrip(",.")
        if candidate and candidate.lower() not in {"alex", "alex rivera"}:
            return candidate
    if lines and re.match(r"^[A-Z][A-Za-z0-9]+(?:\s+[A-Z][A-Za-z0-9]+){1,2}$", lines[-1]):
        if lines[-1].lower() not in {"alex rivera"}:
            return lines[-1]
    return None


class MockLLMProvider(LLMProvider):
    """Rule-based offline extractor and deterministic hash-based embedder."""

    name = "mock"

    def extract_document(
        self,
        raw_text: str,
        *,
        source_type: Literal["email", "pdf"],
        default_date: str | None = None,
    ) -> ExtractedDocument:
        clean_text = _strip_prompt_injections(raw_text)

        inv_match = _INV_NO_RE.search(clean_text)
        invoice_number = inv_match.group(1) if inv_match else None

        amount: str | None = None
        currency: str | None = None
        m_before = _AMOUNT_CURR_BEFORE_RE.search(clean_text)
        m_after = _AMOUNT_CURR_AFTER_RE.search(clean_text)
        if m_before:
            currency, amount = m_before.group(1), m_before.group(2)
        elif m_after:
            amount, currency = m_after.group(1), m_after.group(2)

        due_match = _DUE_DATE_RE.search(clean_text)
        due_date = due_match.group(1) if due_match else None

        doc_date_match = _DOC_DATE_RE.search(clean_text)
        if doc_date_match:
            doc_date = doc_date_match.group(1)
        else:
            all_dates = _DATE_RE.findall(clean_text)
            non_due = [d for d in all_dates if d != due_date]
            doc_date = non_due[0] if non_due else default_date

        ref_match = _PAY_REF_RE.search(clean_text)
        payment_reference = ref_match.group(1).upper() if ref_match else None

        # Classify document type
        if source_type == "pdf" and _INVOICE_KEYWORDS_RE.search(clean_text):
            doc_type: Literal["invoice", "payment", "unrelated"] = "invoice"
        elif _PAYMENT_KEYWORDS_RE.search(clean_text) and amount is not None:
            doc_type = "payment"
        elif _INVOICE_KEYWORDS_RE.search(clean_text) and amount is not None:
            doc_type = "invoice"
        else:
            doc_type = "unrelated"

        if doc_type == "unrelated":
            return ExtractedDocument(
                type="unrelated",
                client=None,
                invoice_number=None,
                amount=None,
                currency=None,
                date=default_date or doc_date,
                due_date=None,
                payment_reference=None,
            )

        client = _extract_client(clean_text)
        return ExtractedDocument(
            type=doc_type,
            client=client,
            invoice_number=invoice_number,
            amount=amount,
            currency=currency,
            date=doc_date,
            due_date=due_date if doc_type == "invoice" else None,
            payment_reference=payment_reference if doc_type == "payment" else None,
        )

    def embed_text(self, text: str) -> list[float]:
        """Deterministic 768-dim unit vector for offline plumbing tests only."""
        dim = 768
        vec = [0.0] * dim
        tokens = re.findall(r"[a-z0-9-]+", text.lower())
        if not tokens:
            return vec
        for tok in tokens:
            digest = hashlib.sha256(tok.encode("utf-8")).digest()
            idx = int.from_bytes(digest[:4], "big") % dim
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            vec[idx] += sign
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]
