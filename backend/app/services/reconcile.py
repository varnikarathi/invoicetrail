"""Deterministic plain-Python reconciliation engine (NO LLM).

All monetary math uses Decimal. Rules execute in strict priority order:
  1. Untrusted sender (header-based) -> review, never paid, never mutates invoice status
  6. Deduplication:
     - With payment_reference: dedupe by (reference, amount, currency, invoice_number)
     - Without payment_reference: same client + amount + currency within 3 days -> review
  2. Same invoice_number, currency, full amount -> paid
  3. Same invoice_number, currency, lower total -> partly_paid (sum multiple payments)
  4. Only client + amount match, overpayment, or currency mismatch -> review
  5. No payment and past due_date -> overdue (with days_overdue), else unpaid
"""

from __future__ import annotations

import datetime as dt
import hashlib
from decimal import Decimal
from typing import Iterable, Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Invoice, Payment, ReviewItem, SourceDocument
from app.schemas import ExtractedDocument
from app.services.sender_trust import is_trusted_sender

CLOSE_DATE_WINDOW_DAYS = 3


def compute_dedupe_key(
    *,
    payment_reference: str | None,
    client: str | None,
    amount: Decimal,
    currency: str,
    invoice_number: str | None,
    payment_date: dt.date,
) -> str:
    """Return a stable SHA-256 deduplication key."""
    if payment_reference:
        raw = (
            f"ref|{payment_reference.strip().upper()}|"
            f"{amount:.2f}|{currency.upper()}|{(invoice_number or '').strip().upper()}"
        )
    else:
        raw = (
            f"noref|{(client or '').strip().lower()}|"
            f"{amount:.2f}|{currency.upper()}|{(invoice_number or '').strip().upper()}|"
            f"{payment_date.isoformat()}"
        )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def ingest_document(
    session: Session,
    *,
    external_id: str,
    source_type: Literal["email", "pdf"],
    filename: str,
    sender: str | None,
    recipient: str | None,
    subject: str | None,
    raw_text: str,
    extracted: ExtractedDocument,
    trusted_domains: Iterable[str],
    origin: Literal["seed", "gmail"] = "seed",
    direction: Literal["incoming", "outgoing"] = "incoming",
    trusted_override: bool | None = None,
) -> SourceDocument:
    """Persist an extracted document and create its Invoice or Payment row if new."""
    existing = session.scalar(
        select(SourceDocument).where(SourceDocument.external_id == external_id)
    )
    if existing is not None:
        return existing

    if trusted_override is not None:
        trusted = trusted_override
    else:
        trusted = True if source_type == "pdf" else is_trusted_sender(sender, trusted_domains)
    doc = SourceDocument(
        external_id=external_id,
        origin=origin,
        direction=direction,
        source_type=source_type,
        filename=filename,
        sender=sender,
        recipient=recipient,
        subject=subject,
        raw_text=raw_text,
        doc_type=extracted.type,
        trusted_sender=trusted,
        extracted_json=extracted.to_comparable_dict(),
    )
    session.add(doc)
    session.flush()

    if extracted.type == "invoice" and extracted.invoice_number and extracted.amount and extracted.currency:
        existing_inv = session.scalar(
            select(Invoice).where(Invoice.invoice_number == extracted.invoice_number)
        )
        if existing_inv is None:
            issue_dt = dt.date.fromisoformat(extracted.date) if extracted.date else dt.date.today()
            due_dt = dt.date.fromisoformat(extracted.due_date) if extracted.due_date else issue_dt
            session.add(
                Invoice(
                    invoice_number=extracted.invoice_number,
                    client=extracted.client or "Unknown Client",
                    amount=extracted.amount,
                    paid_amount=Decimal("0.00"),
                    currency=extracted.currency,
                    issue_date=issue_dt,
                    due_date=due_dt,
                    status="unpaid",
                    is_overdue=False,
                    days_overdue=0,
                    source_document_id=doc.id,
                )
            )
            session.flush()

    elif extracted.type == "payment" and extracted.amount and extracted.currency:
        pay_dt = dt.date.fromisoformat(extracted.date) if extracted.date else dt.date.today()
        dedupe_key = compute_dedupe_key(
            payment_reference=extracted.payment_reference,
            client=extracted.client,
            amount=extracted.amount,
            currency=extracted.currency,
            invoice_number=extracted.invoice_number,
            payment_date=pay_dt,
        )
        session.add(
            Payment(
                source_document_id=doc.id,
                invoice_id=None,
                client=extracted.client,
                invoice_number=extracted.invoice_number,
                amount=extracted.amount,
                currency=extracted.currency,
                payment_date=pay_dt,
                payment_reference=extracted.payment_reference,
                dedupe_key=dedupe_key,
                is_duplicate=False,
                duplicate_of_id=None,
                trusted_sender=trusted,
                status="review",
            )
        )
        session.flush()

    return doc


def _find_candidate_invoice_by_client_amount(
    session: Session,
    *,
    client: str | None,
    amount: Decimal,
    currency: str,
) -> Invoice | None:
    if not client:
        return None
    invoices = session.scalars(select(Invoice).order_by(Invoice.id)).all()
    norm_client = client.strip().lower()
    matches = [
        inv
        for inv in invoices
        if inv.client.strip().lower() == norm_client
        and inv.amount == amount
        and inv.currency == currency
    ]
    return matches[0] if len(matches) == 1 else None


def _upsert_review_item(
    session: Session,
    *,
    payment: Payment,
    candidate_invoice_id: int | None,
    reason_code: str,
    reason: str,
    is_untrusted_sender: bool,
) -> ReviewItem:
    existing = session.scalar(
        select(ReviewItem).where(ReviewItem.source_document_id == payment.source_document_id)
    )
    evidence = {
        "payment_id": payment.id,
        "client": payment.client,
        "invoice_number": payment.invoice_number,
        "amount": f"{payment.amount:.2f}",
        "currency": payment.currency,
        "payment_date": payment.payment_date.isoformat(),
        "payment_reference": payment.payment_reference,
        "sender": payment.source_document.sender,
        "subject": payment.source_document.subject,
    }
    if existing is not None:
        if existing.decision == "pending":
            existing.candidate_invoice_id = candidate_invoice_id
            existing.payment_id = payment.id
            existing.reason_code = reason_code
            existing.reason = reason
            existing.is_untrusted_sender = is_untrusted_sender
            existing.evidence = evidence
        return existing

    item = ReviewItem(
        source_document_id=payment.source_document_id,
        candidate_invoice_id=candidate_invoice_id,
        payment_id=payment.id,
        reason_code=reason_code,
        reason=reason,
        is_untrusted_sender=is_untrusted_sender,
        evidence=evidence,
        decision="pending",
    )
    session.add(item)
    session.flush()
    return item


def reconcile_all(
    session: Session,
    *,
    today: dt.date,
    trusted_domains: Iterable[str],
) -> None:
    """Reconcile all payments and invoices deterministically in plain Python."""
    payments = session.scalars(select(Payment).order_by(Payment.payment_date, Payment.id)).all()
    invoices_by_no = {
        inv.invoice_number: inv
        for inv in session.scalars(select(Invoice).order_by(Invoice.id)).all()
    }

    seen_ref_keys: dict[str, Payment] = {}
    seen_noref_payments: list[Payment] = []

    for payment in payments:
        # Refresh header-based sender trust
        src = payment.source_document
        trusted = True if src.source_type == "pdf" else is_trusted_sender(src.sender, trusted_domains)
        payment.trusted_sender = trusted

        # Honour persisted human review decisions (never undo Confirm/Reject)
        existing_review = session.scalar(
            select(ReviewItem).where(ReviewItem.source_document_id == payment.source_document_id)
        )
        if existing_review is not None and existing_review.decision != "pending":
            if existing_review.decision == "rejected":
                payment.status = "rejected"
                payment.invoice_id = None
            elif existing_review.decision == "confirmed":
                payment.status = "applied"
                payment.invoice_id = existing_review.candidate_invoice_id
                if payment.payment_reference:
                    seen_ref_keys.setdefault(payment.dedupe_key, payment)
            continue

        # Rule 1: Untrusted sender check FIRST -> review, never paid, never mutates invoice
        if not trusted:
            payment.status = "review"
            payment.invoice_id = None
            cand = (
                invoices_by_no.get(payment.invoice_number)
                if payment.invoice_number
                else _find_candidate_invoice_by_client_amount(
                    session,
                    client=payment.client,
                    amount=payment.amount,
                    currency=payment.currency,
                )
            )
            _upsert_review_item(
                session,
                payment=payment,
                candidate_invoice_id=cand.id if cand else None,
                reason_code="untrusted_sender",
                reason="Sender domain is not in TRUSTED_SENDER_DOMAINS; verify before applying.",
                is_untrusted_sender=True,
            )
            continue

        # Rule 6: Deduplication
        if payment.payment_reference:
            if payment.dedupe_key in seen_ref_keys:
                original = seen_ref_keys[payment.dedupe_key]
                payment.is_duplicate = True
                payment.duplicate_of_id = original.id
                payment.status = "duplicate"
                payment.invoice_id = original.invoice_id
                continue
        else:
            # Missing payment reference: check for same-client, same-amount, close-date payment
            norm_client = (payment.client or "").strip().lower()
            close_match = next(
                (
                    prev
                    for prev in seen_noref_payments
                    if (prev.client or "").strip().lower() == norm_client
                    and prev.amount == payment.amount
                    and prev.currency == payment.currency
                    and (
                        not payment.invoice_number
                        or not prev.invoice_number
                        or prev.invoice_number == payment.invoice_number
                    )
                    and abs((payment.payment_date - prev.payment_date).days) <= CLOSE_DATE_WINDOW_DAYS
                ),
                None,
            )
            if close_match is not None:
                payment.status = "review"
                payment.invoice_id = None
                cand = invoices_by_no.get(payment.invoice_number) if payment.invoice_number else None
                _upsert_review_item(
                    session,
                    payment=payment,
                    candidate_invoice_id=cand.id if cand else None,
                    reason_code="possible_duplicate_no_ref",
                    reason=(
                        "Payment has no reference and matches an earlier payment by "
                        "client, amount, and close date."
                    ),
                    is_untrusted_sender=False,
                )
                continue

        # Rule 4a: Missing invoice number -> review
        if not payment.invoice_number:
            payment.status = "review"
            payment.invoice_id = None
            cand = _find_candidate_invoice_by_client_amount(
                session,
                client=payment.client,
                amount=payment.amount,
                currency=payment.currency,
            )
            _upsert_review_item(
                session,
                payment=payment,
                candidate_invoice_id=cand.id if cand else None,
                reason_code="missing_invoice_number",
                reason="Payment email does not state an invoice number.",
                is_untrusted_sender=False,
            )
            if not payment.payment_reference:
                seen_noref_payments.append(payment)
            continue

        inv = invoices_by_no.get(payment.invoice_number)
        if inv is None:
            payment.status = "review"
            payment.invoice_id = None
            _upsert_review_item(
                session,
                payment=payment,
                candidate_invoice_id=None,
                reason_code="unmatched_payment",
                reason=f"Referenced invoice {payment.invoice_number} was not found.",
                is_untrusted_sender=False,
            )
            continue

        # Rule 4b: Currency mismatch -> review
        if payment.currency != inv.currency:
            payment.status = "review"
            payment.invoice_id = None
            _upsert_review_item(
                session,
                payment=payment,
                candidate_invoice_id=inv.id,
                reason_code="currency_mismatch",
                reason=(
                    f"Payment currency ({payment.currency}) does not match "
                    f"invoice currency ({inv.currency})."
                ),
                is_untrusted_sender=False,
            )
            continue

        # Valid candidate payment for this invoice
        payment.invoice_id = inv.id
        payment.status = "applied"
        payment.is_duplicate = False
        payment.duplicate_of_id = None
        if payment.payment_reference:
            seen_ref_keys[payment.dedupe_key] = payment
        else:
            seen_noref_payments.append(payment)

    session.flush()

    # Compute invoice totals & statuses (Rules 2, 3, 4c, 5)
    for inv in invoices_by_no.values():
        applied = session.scalars(
            select(Payment)
            .where(
                Payment.invoice_id == inv.id,
                Payment.status == "applied",
                Payment.is_duplicate.is_(False),
            )
            .order_by(Payment.payment_date, Payment.id)
        ).all()
        paid_sum = sum((p.amount for p in applied), Decimal("0.00"))
        inv.paid_amount = paid_sum

        if paid_sum > inv.amount:
            # Rule 4c: Overpayment -> review (unless human already confirmed)
            latest_payment = applied[-1]
            existing_rev = session.scalar(
                select(ReviewItem).where(
                    ReviewItem.source_document_id == latest_payment.source_document_id
                )
            )
            if existing_rev is not None and existing_rev.decision == "confirmed":
                inv.status = "paid"
                inv.is_overdue = False
                inv.days_overdue = 0
            else:
                inv.status = "review"
                inv.is_overdue = False
                inv.days_overdue = 0
                _upsert_review_item(
                    session,
                    payment=latest_payment,
                    candidate_invoice_id=inv.id,
                    reason_code="overpayment",
                    reason=(
                        f"Applied payments ({paid_sum:.2f} {inv.currency}) exceed "
                        f"invoice amount ({inv.amount:.2f} {inv.currency})."
                    ),
                    is_untrusted_sender=False,
                )
        elif paid_sum == inv.amount:
            inv.status = "paid"
            inv.is_overdue = False
            inv.days_overdue = 0
        elif Decimal("0.00") < paid_sum < inv.amount:
            inv.status = "partly_paid"
            if today > inv.due_date:
                inv.is_overdue = True
                inv.days_overdue = (today - inv.due_date).days
            else:
                inv.is_overdue = False
                inv.days_overdue = 0
        else:
            if today > inv.due_date:
                inv.status = "overdue"
                inv.is_overdue = True
                inv.days_overdue = (today - inv.due_date).days
            else:
                inv.status = "unpaid"
                inv.is_overdue = False
                inv.days_overdue = 0

    session.flush()


def apply_review_decision(
    session: Session,
    *,
    review_id: int,
    decision: Literal["confirmed", "rejected"],
    today: dt.date,
    trusted_domains: Iterable[str],
) -> ReviewItem:
    """Persist a human Confirm/Reject decision and re-run reconciliation."""
    item = session.get(ReviewItem, review_id)
    if item is None:
        raise ValueError(f"ReviewItem {review_id} not found")
    item.decision = decision
    item.decided_at = dt.datetime.now(dt.timezone.utc)
    session.flush()
    reconcile_all(session, today=today, trusted_domains=trusted_domains)
    return item


def compute_totals_by_currency(session: Session) -> dict[str, dict[str, Decimal | int]]:
    """Compute outstanding and overdue totals per currency using balance_remaining.

    Never sums different currencies into one total.
    """
    invoices = session.scalars(select(Invoice)).all()
    totals: dict[str, dict[str, Decimal | int]] = {}
    for inv in invoices:
        rem = inv.balance_remaining
        if rem <= Decimal("0.00"):
            continue
        bucket = totals.setdefault(
            inv.currency,
            {
                "outstanding_total": Decimal("0.00"),
                "outstanding_count": 0,
                "overdue_total": Decimal("0.00"),
                "overdue_count": 0,
            },
        )
        bucket["outstanding_total"] = Decimal(bucket["outstanding_total"]) + rem
        bucket["outstanding_count"] = int(bucket["outstanding_count"]) + 1
        if inv.is_overdue:
            bucket["overdue_total"] = Decimal(bucket["overdue_total"]) + rem
            bucket["overdue_count"] = int(bucket["overdue_count"]) + 1
    return totals
