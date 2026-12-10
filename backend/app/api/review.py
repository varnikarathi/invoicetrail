"""Review queue API endpoints."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.deps import get_db
from app.models import ReviewItem
from app.services.reconcile import apply_review_decision

router = APIRouter(prefix="/api/review", tags=["review"])
REFERENCE_TODAY = dt.date(2026, 12, 10)


class ReviewDecisionRequest(BaseModel):
    decision: Literal["confirmed", "rejected"]


def _fmt_dec(val: Decimal) -> str:
    return f"{Decimal(val):.2f}"


def _serialize_review(item: ReviewItem) -> dict:
    src = item.source_document
    cand = item.candidate_invoice
    return {
        "id": item.id,
        "reason_code": item.reason_code,
        "reason": item.reason,
        "is_untrusted_sender": item.is_untrusted_sender,
        "decision": item.decision,
        "evidence": item.evidence,
        "email": {
            "id": src.id,
            "sender": src.sender,
            "subject": src.subject,
            "filename": src.filename,
            "raw_text": src.raw_text,
            "trusted_sender": src.trusted_sender,
        },
        "candidate_invoice": (
            {
                "id": cand.id,
                "invoice_number": cand.invoice_number,
                "client": cand.client,
                "amount": _fmt_dec(cand.amount),
                "paid_amount": _fmt_dec(cand.paid_amount),
                "balance_remaining": _fmt_dec(cand.balance_remaining),
                "currency": cand.currency,
                "due_date": cand.due_date.isoformat(),
                "status": cand.status,
                "is_overdue": cand.is_overdue,
                "days_overdue": cand.days_overdue,
            }
            if cand is not None
            else None
        ),
    }


@router.get("")
def list_pending_reviews(db: Session = Depends(get_db)) -> dict:
    items = db.scalars(
        select(ReviewItem)
        .where(ReviewItem.decision == "pending")
        .order_by(ReviewItem.id.asc())
    ).all()
    return {
        "pending_count": len(items),
        "items": [_serialize_review(item) for item in items],
    }


@router.post("/{review_id}/decision")
def decide_review(
    review_id: int,
    body: ReviewDecisionRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict:
    try:
        updated = apply_review_decision(
            db,
            review_id=review_id,
            decision=body.decision,
            today=REFERENCE_TODAY,
            trusted_domains=settings.trusted_domain_set,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    db.commit()
    pending_count = len(
        db.scalars(select(ReviewItem).where(ReviewItem.decision == "pending")).all()
    )
    return {
        "item": _serialize_review(updated),
        "pending_count": pending_count,
    }
