"""Reminder draft generation, strict validation, editing, and approval.

Never sends emails. Approval only updates database status.
"""

from __future__ import annotations

import datetime as dt
import re
from decimal import Decimal
from typing import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Invoice, ReminderDraft
from app.providers.base import LLMProvider
from app.services.sender_trust import extract_sender_domain, is_trusted_sender

_DECIMAL_AMOUNT_RE = re.compile(r"\b\d+(?:,\d{3})*\.\d{2}\b")


def resolve_client_email(invoice: Invoice) -> str | None:
    """Return the client email address from the invoice source document if available."""
    src = invoice.source_document
    # Outgoing invoice emails have the client in recipient; incoming have client in sender
    if src.source_type == "email":
        candidate = (src.recipient or "").strip()
        if candidate and "@" in candidate:
            return candidate
        sender = (src.sender or "").strip()
        if sender and "@" in sender:
            return sender
    return None


def check_draft_eligibility(
    invoice: Invoice, trusted_domains: Iterable[str]
) -> tuple[bool, str | None, str | None]:
    """Return (eligible, reason_if_ineligible, client_email)."""
    if invoice.status == "review":
        return False, "Invoice is in review and cannot receive a reminder.", None
    if invoice.status == "paid" or invoice.balance_remaining <= Decimal("0.00"):
        return False, "Invoice is already paid.", None
    if not invoice.is_overdue or invoice.days_overdue <= 0:
        return False, "Invoice is not overdue yet.", None

    client_email = resolve_client_email(invoice)
    if not client_email or extract_sender_domain(client_email) is None:
        return False, "Client email address is unknown.", None
    if not is_trusted_sender(client_email, trusted_domains):
        return False, "Client email domain is not in trusted sender domains.", None

    return True, None, client_email


def plain_template_draft(invoice: Invoice) -> tuple[str, str]:
    """Deterministic fallback template using DB values only."""
    subject = f"Payment reminder: {invoice.invoice_number} ({invoice.balance_remaining:.2f} {invoice.currency})"
    body = (
        f"Hi {invoice.client} team,\n\n"
        f"This is a reminder that invoice {invoice.invoice_number} "
        f"(due {invoice.due_date.isoformat()}, overdue by {invoice.days_overdue} days) "
        f"has a remaining balance of {invoice.balance_remaining:.2f} {invoice.currency}.\n\n"
        f"Please let us know when payment will be sent.\n\n"
        f"Thanks,\nAlex Rivera"
    )
    return subject, body


def validate_draft_body(body: str, invoice: Invoice) -> bool:
    """Ensure draft contains DB invoice number and balance, and no foreign amounts."""
    if invoice.invoice_number not in body:
        return False
    expected_balance = f"{invoice.balance_remaining:.2f}"
    if expected_balance not in body:
        return False

    allowed_amounts = {expected_balance, f"{Decimal(invoice.amount):.2f}"}
    found_amounts = {m.replace(",", "") for m in _DECIMAL_AMOUNT_RE.findall(body)}
    if not found_amounts.issubset(allowed_amounts):
        return False
    return True


def generate_reminder_draft(
    session: Session,
    *,
    invoice_id: int,
    provider: LLMProvider,
    trusted_domains: Iterable[str],
    force_overwrite: bool = False,
) -> tuple[ReminderDraft, bool]:
    """Create or regenerate a reminder draft for an eligible overdue invoice.

    Returns (draft, preserved_existing_edits).
    """
    invoice = session.get(Invoice, invoice_id)
    if invoice is None:
        raise ValueError(f"Invoice {invoice_id} not found")

    eligible, reason, client_email = check_draft_eligibility(invoice, trusted_domains)
    if not eligible or client_email is None:
        raise ValueError(reason or "Invoice is not eligible for a reminder draft.")

    existing = session.scalar(
        select(ReminderDraft).where(ReminderDraft.invoice_id == invoice.id)
    )
    if existing is not None and existing.status in ("edited", "approved") and not force_overwrite:
        return existing, True

    subject, fallback_body = plain_template_draft(invoice)
    try:
        candidate_body = provider.draft_reminder_wording(
            client=invoice.client,
            invoice_number=invoice.invoice_number,
            balance_remaining=f"{invoice.balance_remaining:.2f}",
            currency=invoice.currency,
            due_date=invoice.due_date.isoformat(),
            days_overdue=invoice.days_overdue,
        )
        body = candidate_body if validate_draft_body(candidate_body, invoice) else fallback_body
    except Exception:
        body = fallback_body

    now = dt.datetime.now(dt.timezone.utc)
    if existing is not None:
        existing.recipient_email = client_email
        existing.subject = subject
        existing.body = body
        existing.status = "draft"
        existing.updated_at = now
        existing.approved_at = None
        session.flush()
        return existing, False

    draft = ReminderDraft(
        invoice_id=invoice.id,
        recipient_email=client_email,
        subject=subject,
        body=body,
        status="draft",
        created_at=now,
        updated_at=now,
    )
    session.add(draft)
    session.flush()
    return draft, False


def update_reminder_draft(
    session: Session,
    *,
    invoice_id: int,
    subject: str,
    body: str,
) -> ReminderDraft:
    draft = session.scalar(
        select(ReminderDraft).where(ReminderDraft.invoice_id == invoice_id)
    )
    if draft is None:
        raise ValueError("No reminder draft exists for this invoice.")
    draft.subject = subject.strip()
    draft.body = body.strip()
    draft.status = "edited"
    draft.updated_at = dt.datetime.now(dt.timezone.utc)
    draft.approved_at = None
    session.flush()
    return draft


def approve_reminder_draft(session: Session, *, invoice_id: int) -> ReminderDraft:
    """Mark draft as approved. Never sends email."""
    draft = session.scalar(
        select(ReminderDraft).where(ReminderDraft.invoice_id == invoice_id)
    )
    if draft is None:
        raise ValueError("No reminder draft exists for this invoice.")
    now = dt.datetime.now(dt.timezone.utc)
    draft.status = "approved"
    draft.approved_at = now
    draft.updated_at = now
    session.flush()
    return draft


def generate_missing_reminder_drafts(
    session: Session,
    *,
    provider: LLMProvider,
    trusted_domains: Iterable[str],
) -> int:
    """Idempotently generate drafts for eligible overdue invoices without one."""
    invoices = session.scalars(select(Invoice).order_by(Invoice.id)).all()
    created = 0
    for inv in invoices:
        eligible, _, _ = check_draft_eligibility(inv, trusted_domains)
        if not eligible:
            continue
        existing = session.scalar(
            select(ReminderDraft).where(ReminderDraft.invoice_id == inv.id)
        )
        if existing is not None:
            continue
        generate_reminder_draft(
            session,
            invoice_id=inv.id,
            provider=provider,
            trusted_domains=trusted_domains,
            force_overwrite=False,
        )
        created += 1
    return created
