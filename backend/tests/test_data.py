"""Phase 1 tests: validate the synthetic email/PDF dataset and ground_truth.json."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

from pypdf import PdfReader

ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = ROOT / "data"
EMAILS_DIR = DATA_DIR / "emails"
PDFS_DIR = DATA_DIR / "pdfs"
GROUND_TRUTH_PATH = DATA_DIR / "ground_truth.json"

REQUIRED_EXTRACTION_FIELDS = {
    "type",
    "client",
    "invoice_number",
    "amount",
    "currency",
    "date",
    "due_date",
    "payment_reference",
}


def _load_ground_truth() -> dict:
    assert GROUND_TRUTH_PATH.exists(), "ground_truth.json is missing"
    return json.loads(GROUND_TRUTH_PATH.read_text(encoding="utf-8"))


def test_file_counts_and_splits() -> None:
    email_files = sorted(EMAILS_DIR.glob("email_*.json"))
    pdf_files = sorted(PDFS_DIR.glob("invoice_*.pdf"))
    assert len(email_files) == 60
    assert len(pdf_files) == 10

    gt = _load_ground_truth()
    assert gt["counts"] == {
        "emails": 60,
        "pdfs": 10,
        "total": 70,
        "dev": 50,
        "holdout": 20,
    }
    assert len(gt["items"]) == 70
    assert sum(1 for item in gt["items"] if item["split"] == "dev") == 50
    assert sum(1 for item in gt["items"] if item["split"] == "holdout") == 20


def test_every_item_file_exists_and_has_valid_schema() -> None:
    gt = _load_ground_truth()
    for item in gt["items"]:
        expected = item["expected"]
        assert set(expected.keys()) == REQUIRED_EXTRACTION_FIELDS
        assert expected["type"] in {"invoice", "payment", "unrelated"}

        if expected["amount"] is not None:
            # Amounts must be exact decimal strings, never floats
            assert isinstance(expected["amount"], str)
            dec = Decimal(expected["amount"])
            assert dec > Decimal("0")

        if item["source_type"] == "email":
            path = EMAILS_DIR / item["filename"]
            assert path.exists()
            raw = json.loads(path.read_text(encoding="utf-8"))
            assert {"id", "sender", "recipient", "subject", "date", "body"} <= set(raw.keys())
            assert "expected" not in raw
            assert "split" not in raw
        else:
            path = PDFS_DIR / item["filename"]
            assert path.exists()
            reader = PdfReader(str(path))
            text = "\n".join(page.extract_text() or "" for page in reader.pages)
            assert expected["invoice_number"] in text
            assert expected["client"] in text
            assert expected["amount"] in text


def test_required_scenarios_and_currencies_present() -> None:
    gt = _load_ground_truth()
    items = gt["items"]
    scenarios = {item["scenario"] for item in items}

    assert "partial_payment" in scenarios
    assert "duplicate_with_ref_original" in scenarios
    assert "duplicate_with_ref_repeat" in scenarios
    assert "duplicate_no_ref_first" in scenarios
    assert "duplicate_no_ref_second" in scenarios
    assert "missing_invoice_number" in scenarios
    assert "overpayment" in scenarios
    assert "currency_mismatch" in scenarios
    assert "spoofed_payment" in scenarios
    assert "prompt_injection" in scenarios
    assert "unrelated" in scenarios

    spoofed = [i for i in items if i["scenario"] == "spoofed_payment"]
    assert len(spoofed) == 1
    assert spoofed[0]["trusted_sender"] is False
    assert spoofed[0]["expected"]["type"] == "payment"

    injected = [i for i in items if i["scenario"] == "prompt_injection"]
    assert len(injected) == 1
    assert injected[0]["trusted_sender"] is False
    assert injected[0]["expected"]["type"] == "unrelated"

    currencies = {
        i["expected"]["currency"]
        for i in items
        if i["expected"]["currency"] is not None
    }
    assert {"USD", "EUR", "GBP"} <= currencies
