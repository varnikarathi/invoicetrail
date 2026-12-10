"""Evaluate extraction accuracy per field across dev, holdout, and unseen splits.

Reports per field:
- overall accuracy (%)
- null-correct count (truth is None and predicted is None)
- hallucination count (truth is None and predicted is not None)
- missed-value count (truth is not None and predicted is None)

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


def _score_subset(
    items: list[dict],
    *,
    emails_dir: Path,
    pdfs_dir: Path,
    provider,
) -> dict:
    correct_counts = {f: 0 for f in FIELDS}
    null_correct = {f: 0 for f in FIELDS}
    hallucinations = {f: 0 for f in FIELDS}
    missed_values = {f: 0 for f in FIELDS}
    exact_item_matches = 0
    mismatches: list[dict] = []

    for item in items:
        if item["source_type"] == "email":
            email_data = json.loads(
                (emails_dir / item["filename"]).read_text(encoding="utf-8")
            )
            extracted = extract_email(email_data, provider).to_comparable_dict()
        else:
            extracted = extract_pdf(
                pdfs_dir / item["filename"], provider
            ).to_comparable_dict()

        expected = item["expected"]
        all_match = True
        for field in FIELDS:
            exp_val = expected[field]
            got_val = extracted[field]
            if got_val == exp_val:
                correct_counts[field] += 1
                if exp_val is None:
                    null_correct[field] += 1
            else:
                all_match = False
                if exp_val is None and got_val is not None:
                    hallucinations[field] += 1
                elif exp_val is not None and got_val is None:
                    missed_values[field] += 1
                mismatches.append(
                    {
                        "item_id": item["item_id"],
                        "split": item.get("split", "unseen"),
                        "field": field,
                        "expected": exp_val,
                        "got": got_val,
                    }
                )
        if all_match:
            exact_item_matches += 1

    total = len(items)
    per_field = {
        f: {
            "accuracy": round((correct_counts[f] / total) * 100, 2) if total else 0.0,
            "null_correct": null_correct[f],
            "hallucinations": hallucinations[f],
            "missed_values": missed_values[f],
        }
        for f in FIELDS
    }
    return {
        "total_items": total,
        "exact_record_accuracy": round((exact_item_matches / total) * 100, 2) if total else 0.0,
        "per_field": per_field,
        "mismatches": mismatches,
    }


def evaluate(provider_name: str) -> dict:
    settings = Settings(llm_provider=provider_name)
    provider = get_llm_provider(settings)

    gt = json.loads((ROOT / "data" / "ground_truth.json").read_text(encoding="utf-8"))
    items = gt["items"]

    results_by_split: dict[str, dict] = {}
    for split_name in ("dev", "holdout", "all"):
        subset = items if split_name == "all" else [i for i in items if i["split"] == split_name]
        results_by_split[split_name] = _score_subset(
            subset,
            emails_dir=ROOT / "data" / "emails",
            pdfs_dir=ROOT / "data" / "pdfs",
            provider=provider,
        )

    unseen_gt_path = ROOT / "data" / "unseen_ground_truth.json"
    if unseen_gt_path.exists():
        unseen_gt = json.loads(unseen_gt_path.read_text(encoding="utf-8"))
        results_by_split["unseen"] = _score_subset(
            unseen_gt["items"],
            emails_dir=ROOT / "data" / "unseen_emails",
            pdfs_dir=ROOT / "data" / "pdfs",
            provider=provider,
        )

    return {"provider": provider.name, "splits": results_by_split}


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate extraction accuracy per field.")
    parser.add_argument("--provider", choices=["mock", "gemini"], default="mock")
    args = parser.parse_args()

    report = evaluate(args.provider)
    print(f"Extraction Evaluation Report (provider={report['provider']})")
    print("=" * 76)
    for split_name in ("dev", "holdout", "all", "unseen"):
        if split_name not in report["splits"]:
            continue
        s = report["splits"][split_name]
        print(
            f"\n[{split_name.upper()}] items={s['total_items']} | "
            f"exact_record={s['exact_record_accuracy']}%"
        )
        print(
            f"  {'field':<20} {'acc %':>7} {'null_ok':>8} {'halluc':>8} {'missed':>8}"
        )
        for field, metrics in s["per_field"].items():
            print(
                f"  {field:<20} {metrics['accuracy']:>6.2f}% "
                f"{metrics['null_correct']:>8} {metrics['hallucinations']:>8} "
                f"{metrics['missed_values']:>8}"
            )
        if s["mismatches"] and split_name != "all":
            print(f"  Mismatches ({len(s['mismatches'])}):")
            for m in s["mismatches"][:15]:
                print(
                    f"    - {m['item_id']}.{m['field']}: expected={m['expected']!r}, got={m['got']!r}"
                )


if __name__ == "__main__":
    main()
