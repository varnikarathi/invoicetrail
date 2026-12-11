"""Invoices list and detail API endpoints."""

from __future__ import annotations

from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.deps import get_db
from app.models import Invoice, Payment, ReminderDraft, ReviewItem, SourceDocument
from app.providers import get_llm_provider
from app.services.reminders import (
    approve_reminder_draft,
    check_draft_eligibility,
    generate_reminder_draft,
    update_reminder_draft,
)

router = APIRouter(prefix="/api/invoices", tags=["invoices"])


def _fmt_dec(val: Decimal) -> str:
    return f"{Decimal(val):.2f}"


def _serialize_invoice_summary(inv: Invoice) -> dict:
    return {
        "id": inv.id,
        "invoice_number": inv.invoice_number,
        "client": inv.client,
        "amount": _fmt_dec(inv.amount),
        "paid_amount": _fmt_dec(inv.paid_amount),
        "balance_remaining": _fmt_dec(inv.balance_remaining),
        "currency": inv.currency,
        "issue_date": inv.issue_date.isoformat(),
        "due_date": inv.due_date.isoformat(),
        "status": inv.status,
        "is_overdue": inv.is_overdue,
        "days_overdue": inv.days_overdue,
    }


@router.get("")
def list_invoices(
    status: str = Query("all"),
    q: str = Query(""),
    db: Session = Depends(get_db),
) -> dict:
    stmt = select(Invoice).order_by(Invoice.due_date.asc(), Invoice.invoice_number.asc())
    invoices = db.scalars(stmt).all()

    status_filter = status.strip().lower()
    search = q.strip().lower()

    filtered = []
    for inv in invoices:
        if status_filter and status_filter != "all":
            if status_filter == "overdue":
                if not (inv.status == "overdue" or inv.is_overdue):
                    continue
            elif inv.status != status_filter:
                continue

        if search:
            if (
                search not in inv.invoice_number.lower()
                and search not in inv.client.lower()
            ):
                continue

        filtered.append(_serialize_invoice_summary(inv))

    return {"invoices": filtered, "total": len(filtered)}


@router.get("/{invoice_id}")
def get_invoice_detail(invoice_id: int, db: Session = Depends(get_db)) -> dict:
    inv = db.get(Invoice, invoice_id)
    if inv is None:
        raise HTTPException(status_code=404, detail="Invoice not found")

    payments = db.scalars(
        select(Payment)
        .where(Payment.invoice_id == inv.id)
        .order_by(Payment.payment_date.asc(), Payment.id.asc())
    ).all()

    # Gather source documents: invoice source + linked payment sources + any review items targeting this invoice
    doc_ids: list[int] = [inv.source_document_id]
    for p in payments:
        if p.source_document_id not in doc_ids:
            doc_ids.append(p.source_document_id)

    related_reviews = db.scalars(
        select(ReviewItem).where(ReviewItem.candidate_invoice_id == inv.id)
    ).all()
    for r in related_reviews:
        if r.source_document_id not in doc_ids:
            doc_ids.append(r.source_document_id)

    docs = db.scalars(
        select(SourceDocument)
        .where(SourceDocument.id.in_(doc_ids))
        .order_by(SourceDocument.id.asc())
    ).all()

    settings = get_settings()
    eligible, ineligible_reason, client_email = check_draft_eligibility(
        inv, settings.trusted_domain_set
    )
    draft = db.scalar(select(ReminderDraft).where(ReminderDraft.invoice_id == inv.id))

    data = _serialize_invoice_summary(inv)
    data["draft_eligibility"] = {
        "eligible": eligible,
        "reason": ineligible_reason,
        "client_email": client_email,
    }
    data["reminder_draft"] = (
        {
            "id": draft.id,
            "recipient_email": draft.recipient_email,
            "subject": draft.subject,
            "body": draft.body,
            "status": draft.status,
            "updated_at": draft.updated_at.isoformat(),
            "approved_at": draft.approved_at.isoformat() if draft.approved_at else None,
        }
        if draft is not None
        else None
    )
    data["payments"] = [
        {
            "id": p.id,
            "amount": _fmt_dec(p.amount),
            "currency": p.currency,
            "payment_date": p.payment_date.isoformat(),
            "payment_reference": p.payment_reference,
            "status": p.status,
            "is_duplicate": p.is_duplicate,
            "trusted_sender": p.trusted_sender,
        }
        for p in payments
    ]
    data["source_documents"] = [
        {
            "id": d.id,
            "source_type": d.source_type,
            "filename": d.filename,
            "sender": d.sender,
            "subject": d.subject,
            "doc_type": d.doc_type,
            "trusted_sender": d.trusted_sender,
            "raw_text": d.raw_text,
        }
        for d in docs
    ]
    return data


class GenerateDraftRequest(BaseModel):
    force_overwrite: bool = False


class UpdateDraftRequest(BaseModel):
    subject: str
    body: str


def _serialize_draft(draft: ReminderDraft, *, preserved: bool = False) -> dict:
    return {
        "id": draft.id,
        "invoice_id": draft.invoice_id,
        "recipient_email": draft.recipient_email,
        "subject": draft.subject,
        "body": draft.body,
        "status": draft.status,
        "updated_at": draft.updated_at.isoformat(),
        "approved_at": draft.approved_at.isoformat() if draft.approved_at else None,
        "preserved_existing_edits": preserved,
    }


@router.post("/{invoice_id}/reminder-draft")
def post_generate_draft(
    invoice_id: int,
    body: GenerateDraftRequest = GenerateDraftRequest(),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    provider = get_llm_provider(settings)
    try:
        draft, preserved = generate_reminder_draft(
            db,
            invoice_id=invoice_id,
            provider=provider,
            trusted_domains=settings.trusted_domain_set,
            force_overwrite=body.force_overwrite,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    db.commit()
    return _serialize_draft(draft, preserved=preserved)


@router.patch("/{invoice_id}/reminder-draft")
def patch_update_draft(
    invoice_id: int,
    body: UpdateDraftRequest,
    db: Session = Depends(get_db),
) -> dict:
    try:
        draft = update_reminder_draft(
            db,
            invoice_id=invoice_id,
            subject=body.subject,
            body=body.body,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    db.commit()
    return _serialize_draft(draft)


@router.post("/{invoice_id}/reminder-draft/approve")
def post_approve_draft(
    invoice_id: int,
    db: Session = Depends(get_db),
) -> dict:
    try:
        draft = approve_reminder_draft(db, invoice_id=invoice_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    db.commit()
    return _serialize_draft(draft)
