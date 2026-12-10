"""Tests for the hand-written unseen email set and its separate evaluation."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import evaluate_extraction  # noqa: E402


def test_unseen_emails_exist_and_evaluate_separately() -> None:
    unseen_gt = json.loads(
        (ROOT / "data" / "unseen_ground_truth.json").read_text(encoding="utf-8")
    )
    items = unseen_gt["items"]
    assert 10 <= len(items) <= 15
    for item in items:
        assert (ROOT / "data" / "unseen_emails" / item["filename"]).exists()

    report = evaluate_extraction.evaluate("mock")
    assert "unseen" in report["splits"]
    unseen_report = report["splits"]["unseen"]
    assert unseen_report["total_items"] == len(items)
    for field in evaluate_extraction.FIELDS:
        metrics = unseen_report["per_field"][field]
        assert set(metrics.keys()) == {
            "accuracy",
            "null_correct",
            "hallucinations",
            "missed_values",
        }
