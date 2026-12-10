"""Evaluate extraction accuracy per field across dev and holdout splits.

Usage:
    python scripts/evaluate_extraction.py --provider mock
    python scripts/evaluate_extraction.py --provider gemini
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
from app.services.extraction import extract_email, extract_pdf  # noqa: E402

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


def evaluate(provider_name: str) -> dict:
    settings = Settings(llm_provider=provider_name)
    provider = get_llm_provider(settings)

    gt = json.loads((ROOT / "data" / "ground_truth.json").read_text(encoding="utf-8"))
    items = gt["items"]

    results_by_split: dict[str, dict] = {}
    for split_name in ("dev", "holdout", "all"):
        subset = items if split_name == "all" else [i for i in items if i["split"] == split_name]
        correct_counts = {f: 0 for f in FIELDS}
        exact_item_matches = 0
        mismatches: list[dict] = []

        for item in subset:
            if item["source_type"] == "email":
                email_data = json.loads(
                    (ROOT / "data" / "emails" / item["filename"]).read_text(encoding="utf-8")
                )
                extracted = extract_email(email_data, provider).to_comparable_dict()
            else:
                extracted = extract_pdf(
                    ROOT / "data" / "pdfs" / item["filename"], provider
                ).to_comparable_dict()

            expected = item["expected"]
            all_match = True
            for field in FIELDS:
                if extracted[field] == expected[field]:
                    correct_counts[field] += 1
                else:
                    all_match = False
                    mismatches.append(
                        {
                            "item_id": item["item_id"],
                            "split": item["split"],
                            "field": field,
                            "expected": expected[field],
                            "got": extracted[field],
                        }
                    )
            if all_match:
                exact_item_matches += 1

        total = len(subset)
        per_field = {
            f: round((correct_counts[f] / total) * 100, 2) if total else 0.0
            for f in FIELDS
        }
        results_by_split[split_name] = {
            "total_items": total,
            "exact_record_accuracy": round((exact_item_matches / total) * 100, 2) if total else 0.0,
            "per_field_accuracy": per_field,
            "mismatches": mismatches,
        }

    return {"provider": provider.name, "splits": results_by_split}


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate extraction accuracy per field.")
    parser.add_argument("--provider", choices=["mock", "gemini"], default="mock")
    args = parser.parse_args()

    report = evaluate(args.provider)
    print(f"Extraction Evaluation Report (provider={report['provider']})")
    print("=" * 64)
    for split_name in ("dev", "holdout", "all"):
        s = report["splits"][split_name]
        print(
            f"\n[{split_name.upper()}] items={s['total_items']} | "
            f"exact_record={s['exact_record_accuracy']}%"
        )
        for field, acc in s["per_field_accuracy"].items():
            print(f"  {field:<20} {acc:>6.2f}%")
        if s["mismatches"] and split_name != "all":
            print(f"  Mismatches ({len(s['mismatches'])}):")
            for m in s["mismatches"][:10]:
                print(
                    f"    - {m['item_id']}.{m['field']}: expected={m['expected']!r}, got={m['got']!r}"
                )


if __name__ == "__main__":
    main()
