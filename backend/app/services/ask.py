"""Ask service: fixed parameterised SQL queries + vector email search.

The LLM never writes SQL and never supplies monetary figures.
All numbers come strictly from SQL Decimal queries; email search returns
quoted snippets with sender, date, and unverified-sender/stated-amount labels.
"""

from __future__ import annotations

import calendar
import datetime as dt
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Invoice, Payment, ReviewItem, SourceDocument
from app.providers.base import LLMProvider
from app.schemas import AskPlan
from app.services.embeddings import search_email_embeddings
from app.services.reconcile import compute_totals_by_currency

MAX_QUESTION_LENGTH = 300


def resolve_relative_period(
    period: str, *, today: dt.date
) -> tuple[dt.date, dt.date]:
    """Resolve relative date phrases deterministically in Python."""
    if period == "last_month":
        first_this = today.replace(day=1)
        last_prev = first_this - dt.timedelta(days=1)
        first_prev = last_prev.replace(day=1)
        return first_prev, last_prev
    if period == "this_month":
        return today.replace(day=1), today
    if period == "last_7_days":
        return today - dt.timedelta(days=7), today
    if period == "last_30_days":
        return today - dt.timedelta(days=30), today
    raise ValueError(f"Unsupported relative_period: {period!r}")


def _match_client(
    query_client: str | None, known_clients: list[str]
) -> tuple[str | None, str | None]:
    """Match client name against known clients without guessing.

    Returns (matched_client, clarification_message).
    """
    if not query_client:
        return None, (
            f"Please specify a client name. Known clients: {', '.join(known_clients)}."
        )
    norm = query_client.strip().lower()
    exact = [c for c in known_clients if c.strip().lower() == norm]
    if len(exact) == 1:
        return exact[0], None

    partial = [c for c in known_clients if norm in c.strip().lower()]
    if len(partial) == 1:
        return partial[0], None
    if len(partial) > 1:
        return None, (
            f"Multiple clients match '{query_client}': {', '.join(partial)}. "
            "Please specify the exact client name."
        )
    return None, (
        f"No client matched '{query_client}'. Known clients: {', '.join(known_clients)}."
    )


def _pending_review_payments_count(session: Session) -> int:
    return (
        session.scalar(
            select(func.count(ReviewItem.id)).where(ReviewItem.decision == "pending")
        )
        or 0
    )


def _linked_invoice_id_for_doc(session: Session, doc_id: int) -> int | None:
    inv = session.scalar(select(Invoice).where(Invoice.source_document_id == doc_id))
    if inv is not None:
        return inv.id
    pay = session.scalar(select(Payment).where(Payment.source_document_id == doc_id))
    if pay is not None and pay.invoice_id is not None:
        return pay.invoice_id
    rev = session.scalar(select(ReviewItem).where(ReviewItem.source_document_id == doc_id))
    if rev is not None and rev.candidate_invoice_id is not None:
        return rev.candidate_invoice_id
    return None


def _invoice_citation(inv: Invoice, snippet: str = "") -> dict[str, Any]:
    return {
        "source_type": "invoice",
        "id": inv.id,
        "label": f"{inv.invoice_number} · {inv.client}",
        "href": f"/invoices/{inv.id}",
        "snippet": snippet or f"Status: {inv.status}, remaining {inv.balance_remaining:.2f} {inv.currency}",
    }


def _execute_sql_plan(
    session: Session,
    plan: AskPlan,
    *,
    today: dt.date,
    known_clients: list[str],
) -> dict[str, Any]:
    pending_reviews = _pending_review_payments_count(session)
    review_note = (
        f" Awaiting review: {pending_reviews} payments, not included."
        if pending_reviews > 0
        else ""
    )

    if plan.query_name in ("total_outstanding", "total_overdue"):
        totals = compute_totals_by_currency(session)
        is_overdue_query = plan.query_name == "total_overdue"
        parts: list[str] = []
        for curr, vals in sorted(totals.items()):
            amt = Decimal(vals["overdue_total" if is_overdue_query else "outstanding_total"])
            cnt = int(vals["overdue_count" if is_overdue_query else "outstanding_count"])
            if amt > Decimal("0.00"):
                parts.append(f"{amt:.2f} {curr} ({cnt} invoices)")
        if not parts:
            return {
                "answer": "No matching emails or invoices found." + review_note,
                "route": "no_evidence",
                "query_name": plan.query_name,
                "citations": [],
            }
        label = "Total overdue" if is_overdue_query else "Total outstanding"
        invs = session.scalars(
            select(Invoice)
            .where(
                Invoice.is_overdue.is_(True)
                if is_overdue_query
                else Invoice.status != "paid"
            )
            .order_by(Invoice.due_date.asc())
        ).all()
        return {
            "answer": f"{label}: {', '.join(parts)}.{review_note}",
            "route": "sql_query",
            "query_name": plan.query_name,
            "citations": [_invoice_citation(i) for i in invs[:5]],
        }

    if plan.query_name == "client_unpaid_invoices":
        matched_client, clarification = _match_client(plan.client, known_clients)
        if clarification is not None:
            return {
                "answer": clarification,
                "route": "sql_query",
                "query_name": plan.query_name,
                "citations": [],
            }
        invs = [
            inv
            for inv in session.scalars(
                select(Invoice)
                .where(Invoice.client == matched_client)
                .order_by(Invoice.due_date.asc())
            ).all()
            if inv.balance_remaining > Decimal("0.00")
        ]
        if not invs:
            return {
                "answer": "No matching emails or invoices found.",
                "route": "no_evidence",
                "query_name": plan.query_name,
                "citations": [],
            }
        by_curr: dict[str, Decimal] = {}
        for inv in invs:
            by_curr[inv.currency] = by_curr.get(inv.currency, Decimal("0.00")) + inv.balance_remaining
        summary = ", ".join(f"{amt:.2f} {curr}" for curr, amt in sorted(by_curr.items()))
        return {
            "answer": (
                f"{matched_client} has {len(invs)} open invoice(s) totaling {summary}.{review_note}"
            ),
            "route": "sql_query",
            "query_name": plan.query_name,
            "citations": [_invoice_citation(i) for i in invs],
        }

    if plan.query_name == "payments_in_date_range":
        if plan.relative_period:
            start_dt, end_dt = resolve_relative_period(plan.relative_period, today=today)
        elif plan.date_from and plan.date_to:
            start_dt = dt.date.fromisoformat(plan.date_from)
            end_dt = dt.date.fromisoformat(plan.date_to)
        else:
            return {
                "answer": "Please specify a date range (YYYY-MM-DD to YYYY-MM-DD) or period like 'last month'.",
                "route": "sql_query",
                "query_name": plan.query_name,
                "citations": [],
            }

        applied = session.scalars(
            select(Payment)
            .where(
                Payment.payment_date >= start_dt,
                Payment.payment_date <= end_dt,
                Payment.status == "applied",
                Payment.is_duplicate.is_(False),
                Payment.trusted_sender.is_(True),
            )
            .order_by(Payment.payment_date.asc(), Payment.id.asc())
        ).all()

        excluded_in_range = (
            session.scalar(
                select(func.count(Payment.id)).where(
                    Payment.payment_date >= start_dt,
                    Payment.payment_date <= end_dt,
                    (Payment.status == "review") | (Payment.trusted_sender.is_(False)),
                )
            )
            or 0
        )
        excl_note = (
            f" Awaiting review: {excluded_in_range} payments, not included."
            if excluded_in_range > 0
            else ""
        )

        if not applied:
            return {
                "answer": f"No matching emails or invoices found.{excl_note}",
                "route": "no_evidence",
                "query_name": plan.query_name,
                "citations": [],
            }

        by_curr: dict[str, Decimal] = {}
        citations: list[dict[str, Any]] = []
        for p in applied:
            by_curr[p.currency] = by_curr.get(p.currency, Decimal("0.00")) + Decimal(p.amount)
            if p.invoice_id:
                inv = session.get(Invoice, p.invoice_id)
                if inv is not None:
                    citations.append(
                        _invoice_citation(
                            inv,
                            snippet=f"Payment {p.amount:.2f} {p.currency} on {p.payment_date.isoformat()} ({p.payment_reference or 'no ref'})",
                        )
                    )
        totals_str = ", ".join(f"{amt:.2f} {curr}" for curr, amt in sorted(by_curr.items()))
        return {
            "answer": (
                f"Confirmed payments from {start_dt.isoformat()} to {end_dt.isoformat()}: "
                f"{len(applied)} payment(s) totaling {totals_str}.{excl_note}"
            ),
            "route": "sql_query",
            "query_name": plan.query_name,
            "citations": citations[:10],
        }

    if plan.query_name == "invoices_due_within_days":
        days = plan.days or 14
        end_dt = today + dt.timedelta(days=days)
        invs = [
            inv
            for inv in session.scalars(
                select(Invoice)
                .where(Invoice.due_date >= today, Invoice.due_date <= end_dt)
                .order_by(Invoice.due_date.asc())
            ).all()
            if inv.balance_remaining > Decimal("0.00")
        ]
        if not invs:
            return {
                "answer": "No matching emails or invoices found.",
                "route": "no_evidence",
                "query_name": plan.query_name,
                "citations": [],
            }
        by_curr: dict[str, Decimal] = {}
        for inv in invs:
            by_curr[inv.currency] = by_curr.get(inv.currency, Decimal("0.00")) + inv.balance_remaining
        totals_str = ", ".join(f"{amt:.2f} {curr}" for curr, amt in sorted(by_curr.items()))
        return {
            "answer": (
                f"{len(invs)} invoice(s) due between {today.isoformat()} and {end_dt.isoformat()} "
                f"totaling {totals_str} remaining.{review_note}"
            ),
            "route": "sql_query",
            "query_name": plan.query_name,
            "citations": [_invoice_citation(i) for i in invs],
        }

    if plan.query_name == "invoice_status":
        if not plan.invoice_number:
            return {
                "answer": "Please provide an invoice number (e.g. INV-2026-007).",
                "route": "sql_query",
                "query_name": plan.query_name,
                "citations": [],
            }
        inv = session.scalar(
            select(Invoice).where(Invoice.invoice_number == plan.invoice_number.upper())
        )
        if inv is None:
            return {
                "answer": "No matching emails or invoices found.",
                "route": "no_evidence",
                "query_name": plan.query_name,
                "citations": [],
            }
        overdue_note = f", overdue by {inv.days_overdue} days" if inv.is_overdue else ""
        return {
            "answer": (
                f"{inv.invoice_number} ({inv.client}): status is {inv.status}{overdue_note}. "
                f"Total {inv.amount:.2f} {inv.currency}, paid {inv.paid_amount:.2f} {inv.currency}, "
                f"remaining {inv.balance_remaining:.2f} {inv.currency}, due {inv.due_date.isoformat()}."
            ),
            "route": "sql_query",
            "query_name": plan.query_name,
            "citations": [_invoice_citation(inv)],
        }

    return {
        "answer": "No matching emails or invoices found.",
        "route": "no_evidence",
        "query_name": None,
        "citations": [],
    }


def _execute_email_search(
    session: Session,
    *,
    question: str,
    provider: LLMProvider,
) -> dict[str, Any]:
    matches = search_email_embeddings(
        session,
        query=question,
        provider=provider,
        top_k=3,
        min_similarity=0.15,
    )
    if not matches:
        return {
            "answer": "No matching emails or invoices found.",
            "route": "no_evidence",
            "query_name": None,
            "citations": [],
        }

    lines: list[str] = ["Matching email excerpts (quoted from stored emails):"]
    citations: list[dict[str, Any]] = []
    for doc, _score in matches:
        date_str = doc.extracted_json.get("date") or "unknown date"
        trust_label = "" if doc.trusted_sender else " [Unverified sender]"
        ext_amt = doc.extracted_json.get("amount")
        ext_curr = doc.extracted_json.get("currency")
        amt_note = (
            f" (stated in email: {ext_amt} {ext_curr})"
            if ext_amt and ext_curr
            else ""
        )
        # Extract body snippet (strip headers from raw_text if present)
        body_part = doc.raw_text.split("\n\n", 1)[-1].strip()
        snippet = body_part[:220].replace("\n", " ")
        lines.append(
            f'- From {doc.sender or "unknown"} on {date_str}{trust_label}{amt_note}: "{snippet}"'
        )
        inv_id = _linked_invoice_id_for_doc(session, doc.id)
        citations.append(
            {
                "source_type": "email",
                "id": doc.id,
                "label": f"{doc.filename} · {doc.subject or 'No subject'}{trust_label}",
                "href": f"/invoices/{inv_id}#sources" if inv_id is not None else None,
                "snippet": snippet,
            }
        )

    return {
        "answer": "\n".join(lines),
        "route": "email_search",
        "query_name": None,
        "citations": citations,
    }


def answer_question(
    session: Session,
    *,
    question: str,
    provider: LLMProvider,
    today: dt.date,
) -> dict[str, Any]:
    """Answer a user question via validated AskPlan -> SQL catalogue or vector search."""
    cleaned = question.strip()
    if not cleaned:
        raise ValueError("Question cannot be empty.")
    if len(cleaned) > MAX_QUESTION_LENGTH:
        raise ValueError(
            f"Question must be {MAX_QUESTION_LENGTH} characters or fewer (got {len(cleaned)})."
        )

    known_clients = sorted(
        {c for c in session.scalars(select(Invoice.client)).all() if c}
    )
    plan = provider.plan_ask(cleaned, known_clients=known_clients)

    if plan.route == "out_of_scope":
        return {
            "answer": "I can only answer questions about your invoices, payments, and stored emails.",
            "route": "out_of_scope",
            "query_name": None,
            "citations": [],
        }

    if plan.route == "sql_query":
        return _execute_sql_plan(
            session,
            plan,
            today=today,
            known_clients=known_clients,
        )

    return _execute_email_search(session, question=cleaned, provider=provider)
