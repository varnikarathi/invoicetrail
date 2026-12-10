"""Phase 3 tests: deterministic Decimal reconciliation rules and edge cases."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import create_db_engine, create_session_factory, init_db
from app.models import Invoice, Payment, ReviewItem
from app.schemas import ExtractedDocument
from app.services.reconcile import (
    apply_review_decision,
    compute_totals_by_currency,
    ingest_document,
    reconcile_all,
)

TRUSTED = {"freelancer.example", "acme-pay.example", "northstar.example"}
TODAY = dt.date(2026, 12, 10)


@pytest.fixture()
def session() -> Session:
    engine = create_db_engine("sqlite:///:memory:")
    init_db(engine)
    factory = create_session_factory("sqlite:///:memory:")
    # Bind factory to the initialized in-memory engine
    factory.configure(bind=engine)
    with factory() as s:
        yield s


def _add_invoice(
    session: Session,
    *,
    ext_id: str,
    inv_no: str,
    client: str = "Acme Corp",
    amount: str = "1000.00",
    currency: str = "USD",
    issue_date: str = "2026-10-01",
    due_date: str = "2026-11-01",
) -> Invoice:
    ingest_document(
        session,
        external_id=ext_id,
        source_type="email",
        filename=f"{ext_id}.json",
        sender="billing@freelancer.example",
        recipient="ap@acme-pay.example",
        subject=f"Invoice {inv_no}",
        raw_text=f"Invoice {inv_no} for {currency} {amount}",
        extracted=ExtractedDocument(
            type="invoice",
            client=client,
            invoice_number=inv_no,
            amount=amount,
            currency=currency,
            date=issue_date,
            due_date=due_date,
            payment_reference=None,
        ),
        trusted_domains=TRUSTED,
    )
    return session.scalar(select(Invoice).where(Invoice.invoice_number == inv_no))  # type: ignore[return-value]


def _add_payment(
    session: Session,
    *,
    ext_id: str,
    sender: str = "ap@acme-pay.example",
    client: str | None = "Acme Corp",
    inv_no: str | None = "INV-1",
    amount: str = "1000.00",
    currency: str = "USD",
    date: str = "2026-11-05",
    ref: str | None = "PAY-1",
) -> None:
    ingest_document(
        session,
        external_id=ext_id,
        source_type="email",
        filename=f"{ext_id}.json",
        sender=sender,
        recipient="billing@freelancer.example",
        subject=f"Payment {ref or ''}",
        raw_text=f"Paid {currency} {amount}",
        extracted=ExtractedDocument(
            type="payment",
            client=client,
            invoice_number=inv_no,
            amount=amount,
            currency=currency,
            date=date,
            due_date=None,
            payment_reference=ref,
        ),
        trusted_domains=TRUSTED,
    )


def test_rule1_spoofed_exact_match_goes_to_review_and_keeps_overdue(session: Session) -> None:
    inv = _add_invoice(session, ext_id="e1", inv_no="INV-SPOOF", due_date="2026-11-01")
    _add_payment(
        session,
        ext_id="e2",
        sender="billing@acme-support-verify.example",  # untrusted lookalike
        inv_no="INV-SPOOF",
        amount="1000.00",
        currency="USD",
        ref="SPOOF-1",
    )
    reconcile_all(session, today=TODAY, trusted_domains=TRUSTED)

    assert inv.status == "overdue"
    assert inv.is_overdue is True
    assert inv.days_overdue == 39
    assert inv.paid_amount == Decimal("0.00")

    review = session.scalar(select(ReviewItem))
    assert review is not None
    assert review.reason_code == "untrusted_sender"
    assert review.is_untrusted_sender is True
    assert review.decision == "pending"


def test_rule2_exact_match_marks_paid(session: Session) -> None:
    inv = _add_invoice(session, ext_id="e1", inv_no="INV-PAID")
    _add_payment(session, ext_id="e2", inv_no="INV-PAID", amount="1000.00", ref="P-1")
    reconcile_all(session, today=TODAY, trusted_domains=TRUSTED)

    assert inv.status == "paid"
    assert inv.paid_amount == Decimal("1000.00")
    assert inv.is_overdue is False
    assert inv.days_overdue == 0


def test_rule3_partial_payments_sum_and_track_overdue(session: Session) -> None:
    inv = _add_invoice(
        session,
        ext_id="e1",
        inv_no="INV-PART",
        amount="0.30",
        due_date="2026-12-01",
    )
    # Use 0.10 + 0.10 to test exact Decimal arithmetic
    _add_payment(session, ext_id="e2", inv_no="INV-PART", amount="0.10", ref="P-A")
    _add_payment(session, ext_id="e3", inv_no="INV-PART", amount="0.10", ref="P-B")
    reconcile_all(session, today=TODAY, trusted_domains=TRUSTED)

    assert inv.status == "partly_paid"
    assert inv.paid_amount == Decimal("0.20")
    assert inv.is_overdue is True
    assert inv.days_overdue == 9

    # Third payment completes exact total -> paid
    _add_payment(session, ext_id="e4", inv_no="INV-PART", amount="0.10", ref="P-C")
    reconcile_all(session, today=TODAY, trusted_domains=TRUSTED)
    assert inv.status == "paid"
    assert inv.paid_amount == Decimal("0.30")
    assert inv.is_overdue is False


def test_rule4_overpayment_from_partial_payments_goes_to_review(session: Session) -> None:
    inv = _add_invoice(session, ext_id="e1", inv_no="INV-OVER", amount="500.00")
    _add_payment(session, ext_id="e2", inv_no="INV-OVER", amount="300.00", ref="P-1")
    _add_payment(session, ext_id="e3", inv_no="INV-OVER", amount="250.00", ref="P-2")
    reconcile_all(session, today=TODAY, trusted_domains=TRUSTED)

    assert inv.status == "review"
    assert inv.paid_amount == Decimal("550.00")
    review = session.scalar(select(ReviewItem))
    assert review is not None
    assert review.reason_code == "overpayment"


def test_rule4_missing_invoice_number_and_currency_mismatch_go_to_review(session: Session) -> None:
    inv1 = _add_invoice(session, ext_id="e1", inv_no="INV-NOINV", amount="750.00", currency="USD")
    _add_payment(session, ext_id="e2", inv_no=None, amount="750.00", currency="USD", ref="P-NOINV")

    inv2 = _add_invoice(
        session,
        ext_id="e3",
        inv_no="INV-CURR",
        client="Northstar Labs",
        amount="600.00",
        currency="EUR",
    )
    _add_payment(
        session,
        ext_id="e4",
        sender="ap@northstar.example",
        client="Northstar Labs",
        inv_no="INV-CURR",
        amount="600.00",
        currency="USD",
        ref="P-CURR",
    )

    reconcile_all(session, today=TODAY, trusted_domains=TRUSTED)
    reviews = session.scalars(select(ReviewItem).order_by(ReviewItem.id)).all()
    assert [r.reason_code for r in reviews] == ["missing_invoice_number", "currency_mismatch"]
    assert reviews[0].candidate_invoice_id == inv1.id
    assert reviews[1].candidate_invoice_id == inv2.id
    assert inv1.status == "overdue"
    assert inv2.status == "overdue"


def test_rule5_unpaid_and_overdue_without_payments(session: Session) -> None:
    inv_due = _add_invoice(session, ext_id="e1", inv_no="INV-DUE", due_date="2026-12-05")
    inv_future = _add_invoice(session, ext_id="e2", inv_no="INV-FUT", due_date="2026-12-20")
    reconcile_all(session, today=TODAY, trusted_domains=TRUSTED)

    assert inv_due.status == "overdue"
    assert inv_due.is_overdue is True
    assert inv_due.days_overdue == 5

    assert inv_future.status == "unpaid"
    assert inv_future.is_overdue is False
    assert inv_future.days_overdue == 0


def test_rule6_duplicate_with_ref_is_not_summed_and_noref_close_date_goes_to_review(
    session: Session,
) -> None:
    inv1 = _add_invoice(session, ext_id="e1", inv_no="INV-DUP1", amount="1200.00")
    _add_payment(session, ext_id="e2", inv_no="INV-DUP1", amount="1200.00", date="2026-11-18", ref="REF-99")
    _add_payment(session, ext_id="e3", inv_no="INV-DUP1", amount="1200.00", date="2026-11-19", ref="REF-99")

    inv2 = _add_invoice(
        session,
        ext_id="e4",
        inv_no="INV-DUP2",
        client="Northstar Labs",
        amount="900.00",
    )
    _add_payment(
        session,
        ext_id="e5",
        sender="ap@northstar.example",
        client="Northstar Labs",
        inv_no="INV-DUP2",
        amount="900.00",
        date="2026-11-22",
        ref=None,
    )
    _add_payment(
        session,
        ext_id="e6",
        sender="finance@northstar.example",
        client="Northstar Labs",
        inv_no="INV-DUP2",
        amount="900.00",
        date="2026-11-23",
        ref=None,
    )

    reconcile_all(session, today=TODAY, trusted_domains=TRUSTED)

    assert inv1.status == "paid"
    assert inv1.paid_amount == Decimal("1200.00")
    dup_payments = session.scalars(select(Payment).where(Payment.is_duplicate.is_(True))).all()
    assert len(dup_payments) == 1
    assert dup_payments[0].status == "duplicate"

    assert inv2.status == "paid"
    assert inv2.paid_amount == Decimal("900.00")
    review = session.scalar(
        select(ReviewItem).where(ReviewItem.reason_code == "possible_duplicate_no_ref")
    )
    assert review is not None


def test_unrelated_emails_ignored_and_review_decisions_persist(session: Session) -> None:
    inv = _add_invoice(session, ext_id="e1", inv_no="INV-PERSIST", amount="500.00")
    ingest_document(
        session,
        external_id="e_unrel",
        source_type="email",
        filename="e_unrel.json",
        sender="news@devtools.example",
        recipient="billing@freelancer.example",
        subject="Weekly Digest",
        raw_text="Top articles this week.",
        extracted=ExtractedDocument(type="unrelated", date="2026-11-10"),
        trusted_domains=TRUSTED,
    )
    _add_payment(session, ext_id="e2", inv_no=None, amount="500.00", ref="P-MISSING")
    reconcile_all(session, today=TODAY, trusted_domains=TRUSTED)

    assert session.scalar(select(Payment).where(Payment.source_document_id == 2)) is None
    review = session.scalar(select(ReviewItem))
    assert review is not None

    # Confirm the missing-invoice-number payment -> invoice becomes paid
    apply_review_decision(
        session,
        review_id=review.id,
        decision="confirmed",
        today=TODAY,
        trusted_domains=TRUSTED,
    )
    assert inv.status == "paid"
    assert inv.paid_amount == Decimal("500.00")

    # Re-running reconciliation must NOT undo the persisted Confirm decision
    reconcile_all(session, today=TODAY, trusted_domains=TRUSTED)
    assert review.decision == "confirmed"
    assert inv.status == "paid"
    assert inv.paid_amount == Decimal("500.00")


def test_reconcile_is_idempotent(session: Session) -> None:
    _add_invoice(session, ext_id="e1", inv_no="INV-IDEM-1", amount="1000.00")
    _add_invoice(session, ext_id="e2", inv_no="INV-IDEM-2", amount="500.00")
    _add_payment(session, ext_id="e3", inv_no="INV-IDEM-1", amount="1000.00", ref="R1")
    _add_payment(session, ext_id="e4", inv_no="INV-IDEM-1", amount="1000.00", ref="R1")
    _add_payment(session, ext_id="e5", inv_no=None, amount="500.00", ref="R2")

    reconcile_all(session, today=TODAY, trusted_domains=TRUSTED)
    snap1 = {
        "invoices": [(i.invoice_number, i.status, i.paid_amount) for i in session.scalars(select(Invoice).order_by(Invoice.id)).all()],
        "payments": [(p.id, p.status, p.is_duplicate) for p in session.scalars(select(Payment).order_by(Payment.id)).all()],
        "reviews": [(r.id, r.reason_code, r.decision) for r in session.scalars(select(ReviewItem).order_by(ReviewItem.id)).all()],
    }

    reconcile_all(session, today=TODAY, trusted_domains=TRUSTED)
    snap2 = {
        "invoices": [(i.invoice_number, i.status, i.paid_amount) for i in session.scalars(select(Invoice).order_by(Invoice.id)).all()],
        "payments": [(p.id, p.status, p.is_duplicate) for p in session.scalars(select(Payment).order_by(Payment.id)).all()],
        "reviews": [(r.id, r.reason_code, r.decision) for r in session.scalars(select(ReviewItem).order_by(ReviewItem.id)).all()],
    }
    assert snap1 == snap2


def test_several_partial_payments_overshooting_goes_to_review(session: Session) -> None:
    inv = _add_invoice(session, ext_id="e1", inv_no="INV-MULTI-OVER", amount="500.00")
    _add_payment(session, ext_id="e2", inv_no="INV-MULTI-OVER", amount="200.00", ref="P-1")
    _add_payment(session, ext_id="e3", inv_no="INV-MULTI-OVER", amount="200.00", ref="P-2")
    _add_payment(session, ext_id="e4", inv_no="INV-MULTI-OVER", amount="150.00", ref="P-3")

    reconcile_all(session, today=TODAY, trusted_domains=TRUSTED)
    assert inv.status == "review"
    assert inv.paid_amount == Decimal("550.00")


def test_equal_amount_payments_different_invoices_within_3_days_not_review(
    session: Session,
) -> None:
    inv_a = _add_invoice(session, ext_id="e1", inv_no="INV-A", amount="800.00")
    inv_b = _add_invoice(session, ext_id="e2", inv_no="INV-B", amount="800.00")
    _add_payment(
        session,
        ext_id="e3",
        inv_no="INV-A",
        amount="800.00",
        date="2026-11-10",
        ref="REF-A",
    )
    _add_payment(
        session,
        ext_id="e4",
        inv_no="INV-B",
        amount="800.00",
        date="2026-11-11",
        ref="REF-B",
    )

    reconcile_all(session, today=TODAY, trusted_domains=TRUSTED)
    assert inv_a.status == "paid"
    assert inv_b.status == "paid"
    assert session.scalars(select(ReviewItem)).all() == []


def test_overdue_total_uses_balance_remaining_for_partly_paid_overdue(
    session: Session,
) -> None:
    inv = _add_invoice(
        session,
        ext_id="e1",
        inv_no="INV-BAL",
        amount="1000.00",
        currency="EUR",
        due_date="2026-12-01",
    )
    _add_payment(
        session,
        ext_id="e2",
        inv_no="INV-BAL",
        amount="400.00",
        currency="EUR",
        ref="P-BAL",
    )
    reconcile_all(session, today=TODAY, trusted_domains=TRUSTED)

    assert inv.status == "partly_paid"
    assert inv.is_overdue is True
    assert inv.days_overdue == 9
    assert inv.balance_remaining == Decimal("600.00")

    totals = compute_totals_by_currency(session)
    assert totals["EUR"]["overdue_total"] == Decimal("600.00")
    assert totals["EUR"]["outstanding_total"] == Decimal("600.00")
