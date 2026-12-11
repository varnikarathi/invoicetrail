"""Evaluate extraction on a local, gitignored labelled set in data/private/.

Prints item counts and per-field accuracy ONLY; never prints email content.

Usage:
    python scripts/evaluate_private.py --provider mock
    python scripts/evaluate_private.py --provider ollama
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.config import Settings  # noqa: E402
from app.providers import get_llm_provider  # noqa: E402
from app.services.extraction import extract_email  # noqa: E402

FIELDS = [
    "type",
    "client",
    "invoice_number",
    "amount",
    "currency",
    "date",
    "due_date",
    "payment_reference",
]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--provider", choices=["mock", "ollama", "gemini"], default="mock")
    args = parser.parse_args()

    private_dir = ROOT / "data" / "private"
    gt_path = private_dir / "ground_truth.json"
    if not gt_path.exists():
        print("No data/private/ground_truth.json found. See docs/LABELLING.md.")
        return 1

    gt = json.loads(gt_path.read_text(encoding="utf-8"))
    items = gt.get("items", [])
    provider = get_llm_provider(Settings(llm_provider=args.provider))

    correct = {f: 0 for f in FIELDS}
    exact = 0
    for item in items:
        email_data = json.loads((private_dir / item["filename"]).read_text(encoding="utf-8"))
        extracted = extract_email(email_data, provider).to_comparable_dict()
        expected = item["expected"]
        if all(extracted[f] == expected[f] for f in FIELDS):
            exact += 1
        for f in FIELDS:
            if extracted[f] == expected[f]:
                correct[f] += 1

    total = len(items)
    print(f"Private Evaluation (provider={provider.name}, items={total})")
    print(f"Exact record accuracy: {(exact / total) * 100:.2f}%" if total else "No items")
    for f in FIELDS:
        acc = (correct[f] / total) * 100 if total else 0.0
        print(f"  {f:<20} {acc:>6.2f}%")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
