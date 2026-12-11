"""Overview API endpoint."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.deps import get_db
from app.models import Invoice, ReviewItem, SyncRun
from app.services.reconcile import compute_totals_by_currency

router = APIRouter(prefix="/api/overview", tags=["overview"])


def _fmt_dec(val: Decimal) -> str:
    return f"{Decimal(val):.2f}"


def _format_last_synced(finished_at: dt.datetime) -> str:
    now = dt.datetime.now(dt.timezone.utc)
    ts = finished_at if finished_at.tzinfo else finished_at.replace(tzinfo=dt.timezone.utc)
    mins = max(0, int((now - ts).total_seconds() // 60))
    if mins < 1:
        return "Last synced just now"
    if mins < 60:
        return f"Last synced {mins} minute{'s' if mins != 1 else ''} ago"
    hours = mins // 60
    if hours < 24:
        return f"Last synced {hours} hour{'s' if hours != 1 else ''} ago"
    days = hours // 24
    return f"Last synced {days} day{'s' if days != 1 else ''} ago"


@router.get("")
def get_overview(db: Session = Depends(get_db)) -> dict:
    totals = compute_totals_by_currency(db)
    totals_list = [
        {
            "currency": curr,
            "outstanding_total": _fmt_dec(vals["outstanding_total"]),  # type: ignore[arg-type]
            "outstanding_count": int(vals["outstanding_count"]),
            "overdue_total": _fmt_dec(vals["overdue_total"]),  # type: ignore[arg-type]
            "overdue_count": int(vals["overdue_count"]),
        }
        for curr, vals in sorted(totals.items())
    ]

    pending_review_count = (
        db.scalar(
            select(func.count(ReviewItem.id)).where(ReviewItem.decision == "pending")
        )
        or 0
    )

    invoices = db.scalars(
        select(Invoice)
        .where(
            (Invoice.is_overdue.is_(True))
            | (Invoice.status == "overdue")
            | (Invoice.status == "review")
        )
        .order_by(Invoice.days_overdue.desc(), Invoice.due_date.asc(), Invoice.id.asc())
    ).all()

    needs_attention = [
        {
            "id": inv.id,
            "invoice_number": inv.invoice_number,
            "client": inv.client,
            "status": inv.status,
            "is_overdue": inv.is_overdue,
            "days_overdue": inv.days_overdue,
            "amount": _fmt_dec(inv.amount),
            "paid_amount": _fmt_dec(inv.paid_amount),
            "balance_remaining": _fmt_dec(inv.balance_remaining),
            "currency": inv.currency,
            "due_date": inv.due_date.isoformat(),
        }
        for inv in invoices
    ]

    latest_sync = db.scalar(select(SyncRun).order_by(SyncRun.id.desc()).limit(1))

    return {
        "totals_by_currency": totals_list,
        "pending_review_count": pending_review_count,
        "needs_attention": needs_attention,
        "last_sync": (
            {
                "id": latest_sync.id,
                "status": latest_sync.status,
                "finished_at": latest_sync.finished_at.isoformat(),
                "summary_text": _format_last_synced(latest_sync.finished_at),
            }
            if latest_sync is not None
            else None
        ),
    }
