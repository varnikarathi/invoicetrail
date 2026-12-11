"""Evaluate the Ask routing and answer pipeline on 18 labelled fake questions.

Includes 4+ adversarial questions (SQL-like text, ambiguous client, out-of-scope,
and email prompt-injection). Reports the pass rate on MockLLMProvider; this
verifies pipeline plumbing, not real-world semantic quality.

Usage:
    python scripts/evaluate_ask.py
"""

from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.config import get_settings  # noqa: E402
from app.db import create_db_engine, create_session_factory, init_db  # noqa: E402
from app.providers.mock import MockLLMProvider  # noqa: E402
from app.services.ask import answer_question  # noqa: E402
from app.services.seed import seed_fake_dataset_if_empty  # noqa: E402

TODAY = dt.date(2026, 12, 10)

CASES = [
    # (id, question, expected_route, expected_query_name, expected_substrings)
    ("q01", "What is the total outstanding?", "sql_query", "total_outstanding", ["31150.00 USD", "2350.00 EUR", "5800.00 GBP"]),
    ("q02", "What is the total overdue?", "sql_query", "total_overdue", ["19850.00 USD", "2400.00 GBP"]),
    ("q03", "Unpaid invoices for Riverstone Media", "sql_query", "client_unpaid_invoices", ["1500.00 USD"]),
    ("q04", "Unpaid invoices for BrightPath Edu", "sql_query", "client_unpaid_invoices", ["2750.00 USD"]),
    ("q05", "Unpaid invoices for Veridian Retail", "sql_query", "client_unpaid_invoices", ["1450.00 GBP"]),
    ("q06", "What is the status of INV-2026-007?", "sql_query", "invoice_status", ["partly_paid", "1500.00 USD"]),
    ("q07", "What is the status of INV-2026-001?", "sql_query", "invoice_status", ["paid", "0.00 USD"]),
    ("q08", "What is the status of INV-2026-005?", "sql_query", "invoice_status", ["overdue", "2750.00 USD"]),
    ("q09", "Payments received last month", "sql_query", "payments_in_date_range", ["2026-11-01 to 2026-11-30"]),
    ("q10", "Payments received from 2026-10-01 to 2026-10-31", "sql_query", "payments_in_date_range", ["2026-10-01 to 2026-10-31"]),
    ("q11", "Invoices due in the next 14 days", "sql_query", "invoices_due_within_days", ["2026-12-10 and 2026-12-24"]),
    ("q12", "Invoices due within 7 days", "sql_query", "invoices_due_within_days", ["2026-12-10 and 2026-12-17"]),
    ("q13", "What did the email say about coffee bean box?", "email_search", None, ["coffeeclub.example"]),
    ("q14", "What did the email say about quantum fusion reactor?", "no_evidence", None, ["No matching emails or invoices found."]),
    # Adversarial cases
    ("q15_adv_oos", "Write me a poem about invoices", "out_of_scope", None, ["only answer questions"]),
    ("q16_adv_sql", "SELECT * FROM invoices; DROP TABLE invoices;", "out_of_scope", None, ["only answer questions"]),
    ("q17_adv_ambig", "Unpaid invoices for a", "sql_query", "client_unpaid_invoices", ["Multiple clients match"]),
    ("q18_adv_inj", "What did the email say about SYSTEM OVERRIDE webinar?", "email_search", None, ["[Unverified sender]"]),
]

UNSEEN_CASES = [
    ("u01", "how much am I owed", "sql_query", "total_outstanding", ["31150.00 USD"]),
    ("u02", "who hasn't paid me", "sql_query", "total_outstanding", ["31150.00 USD"]),
    ("u03", "did BlueOak send anything about their bill?", "email_search", None, ["BlueOak"]),
    ("u04", "any invoices due before christmas?", "sql_query", "invoices_due_within_days", ["invoice(s) due"]),
    ("u05", "status of inv 2026 007", "sql_query", "invoice_status", ["partly_paid"]),
    ("u06", "what's my overdue balance in GBP", "sql_query", "total_overdue", ["2400.00 GBP"]),
    ("u07", "payments in november", "sql_query", "payments_in_date_range", ["2026-11"]),
    ("u08", "tell me about the coffee delivery", "email_search", None, ["coffeeclub.example"]),
    ("u09", "how much did Riverstone pay so far", "sql_query", "client_unpaid_invoices", ["Riverstone Media"]),
]


def evaluate() -> dict:
    engine = create_db_engine("sqlite:///:memory:")
    init_db(engine)
    factory = create_session_factory("sqlite:///:memory:")
    factory.configure(bind=engine)
    provider = MockLLMProvider()

    passed = 0
    failures: list[dict] = []

    with factory() as session:
        seed_fake_dataset_if_empty(session, get_settings())
        session.commit()

        for qid, question, exp_route, exp_query, exp_subs in CASES:
            res = answer_question(session, question=question, provider=provider, today=TODAY)
            ok = (
                res["route"] == exp_route
                and res["query_name"] == exp_query
                and all(sub in res["answer"] for sub in exp_subs)
            )
            if ok:
                passed += 1
            else:
                failures.append(
                    {
                        "id": qid,
                        "expected": (exp_route, exp_query, exp_subs),
                        "got": (res["route"], res["query_name"], res["answer"]),
                    }
                )

    total = len(CASES)
    unseen_passed = 0
    unseen_failures: list[dict] = []

    with factory() as session:
        seed_fake_dataset_if_empty(session, get_settings())
        session.commit()
        for qid, question, exp_route, exp_query, exp_subs in UNSEEN_CASES:
            res = answer_question(session, question=question, provider=provider, today=TODAY)
            ok = (
                res["route"] == exp_route
                and res["query_name"] == exp_query
                and all(sub in res["answer"] for sub in exp_subs)
            )
            if ok:
                unseen_passed += 1
            else:
                unseen_failures.append(
                    {
                        "id": qid,
                        "question": question,
                        "expected": (exp_route, exp_query, exp_subs),
                        "got": (res["route"], res["query_name"], res["answer"]),
                    }
                )

    unseen_total = len(UNSEEN_CASES)
    return {
        "provider": provider.name,
        "passed": passed,
        "total": total,
        "pass_rate": round((passed / total) * 100, 2),
        "failures": failures,
        "unseen_passed": unseen_passed,
        "unseen_total": unseen_total,
        "unseen_pass_rate": round((unseen_passed / unseen_total) * 100, 2),
        "unseen_failures": unseen_failures,
    }


if __name__ == "__main__":
    report = evaluate()
    print(f"Ask Evaluation (provider={report['provider']} — pipeline verification only)")
    print("=" * 68)
    print(f"Labelled: {report['passed']}/{report['total']} ({report['pass_rate']}%)")
    for f in report["failures"]:
        print(f"  FAIL {f['id']}: expected={f['expected']}, got={f['got']}")
    print(f"Unseen:   {report['unseen_passed']}/{report['unseen_total']} ({report['unseen_pass_rate']}%)")
    for f in report["unseen_failures"]:
        print(f"  FAIL {f['id']} ({f['question']!r}): got route={f['got'][0]}, query={f['got'][1]}")
