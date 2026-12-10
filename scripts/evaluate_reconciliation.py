"""Run extraction + plain-Python reconciliation on data/ and report status accuracy.

Usage:
    python scripts/evaluate_reconciliation.py
"""

from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

from sqlalchemy import select

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.config import Settings  # noqa: E402
from app.db import create_db_engine, create_session_factory, init_db  # noqa: E402
from app.models import Invoice, ReviewItem  # noqa: E402
from app.providers import get_llm_provider  # noqa: E402
from app.services.extraction import extract_email, extract_pdf, format_email_text, read_pdf_text  # noqa: E402
from app.services.reconcile import ingest_document, reconcile_all  # noqa: E402

# Map ground_truth scenario labels to expected invoice status after automatic reconciliation
SCENARIO_TO_EXPECTED_STATUS = {
    "paid_full": "paid",
    "paid_via_two_installments": "paid",
    "paid_with_duplicate_ref_alert": "paid",
    "duplicate_no_ref_review": "paid",  # 1st payment applies, 2nd goes to Review
    "partly_paid_and_overdue": "partly_paid",
    "partly_paid_not_overdue": "partly_paid",
    "overpayment_review": "review",
    "overdue": "overdue",
    "overdue_with_spoofed_payment": "overdue",  # spoofed payment must NOT change overdue status
    "overdue_with_prompt_injection": "overdue",
    "missing_inv_no_review": "overdue",  # payment sits in Review; invoice remains overdue
    "currency_mismatch_review": "unpaid",  # payment sits in Review; invoice due 2026-12-12
    "unpaid": "unpaid",
}


def evaluate_reconciliation() -> dict:
    settings = Settings(llm_provider="mock")
    provider = get_llm_provider(settings)
    gt = json.loads((ROOT / "data" / "ground_truth.json").read_text(encoding="utf-8"))
    today = dt.date.fromisoformat(gt["reference_date"])
    trusted_domains = set(gt["trusted_sender_domains"])

    engine = create_db_engine("sqlite:///:memory:")
    init_db(engine)
    factory = create_session_factory("sqlite:///:memory:")
    factory.configure(bind=engine)

    expected_by_inv: dict[str, tuple[str, str]] = {}

    with factory() as session:
        for item in gt["items"]:
            if item["source_type"] == "email":
                email_data = json.loads(
                    (ROOT / "data" / "emails" / item["filename"]).read_text(encoding="utf-8")
                )
                extracted = extract_email(email_data, provider)
                ingest_document(
                    session,
                    external_id=item["item_id"],
                    source_type="email",
                    filename=item["filename"],
                    sender=email_data["sender"],
                    recipient=email_data["recipient"],
                    subject=email_data["subject"],
                    raw_text=format_email_text(email_data),
                    extracted=extracted,
                    trusted_domains=trusted_domains,
                )
            else:
                pdf_path = ROOT / "data" / "pdfs" / item["filename"]
                extracted = extract_pdf(pdf_path, provider)
                ingest_document(
                    session,
                    external_id=item["item_id"],
                    source_type="pdf",
                    filename=item["filename"],
                    sender="pdf@local",
                    recipient=None,
                    subject=item["filename"],
                    raw_text=read_pdf_text(pdf_path),
                    extracted=extracted,
                    trusted_domains=trusted_domains,
                )

            if item["expected"]["type"] == "invoice":
                inv_no = item["expected"]["invoice_number"]
                expected_status = SCENARIO_TO_EXPECTED_STATUS[item["scenario"]]
                expected_by_inv[inv_no] = (expected_status, item["scenario"])

        reconcile_all(session, today=today, trusted_domains=trusted_domains)

        invoices = session.scalars(select(Invoice).order_by(Invoice.invoice_number)).all()
        reviews = session.scalars(select(ReviewItem).order_by(ReviewItem.id)).all()

        correct = 0
        mismatches: list[dict] = []
        for inv in invoices:
            exp_status, scenario = expected_by_inv[inv.invoice_number]
            if inv.status == exp_status:
                correct += 1
            else:
                mismatches.append(
                    {
                        "invoice_number": inv.invoice_number,
                        "scenario": scenario,
                        "expected": exp_status,
                        "got": inv.status,
                    }
                )

        total = len(invoices)
        return {
            "total_invoices": total,
            "correct": correct,
            "accuracy": round((correct / total) * 100, 2) if total else 0.0,
            "review_items": len(reviews),
            "mismatches": mismatches,
        }


def main() -> None:
    report = evaluate_reconciliation()
    print("Reconciliation Evaluation Report")
    print("=" * 60)
    print(
        f"Invoices: {report['correct']}/{report['total_invoices']} "
        f"({report['accuracy']}%) | Review items: {report['review_items']}"
    )
    if report["mismatches"]:
        print("Mismatches:")
        for m in report["mismatches"]:
            print(
                f"  - {m['invoice_number']} ({m['scenario']}): "
                f"expected={m['expected']}, got={m['got']}"
            )


if __name__ == "__main__":
    main()
