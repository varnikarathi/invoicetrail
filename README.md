# InvoiceTrail

InvoiceTrail helps freelancers see which invoices are unpaid, partly paid, overdue, or in need of review using invoice and payment emails.

## Extraction accuracy

The offline mock provider (`LLM_PROVIDER=mock`) verifies the extraction, validation, and evaluation pipeline; its accuracy numbers do **not** represent real-world extraction quality on varied email formats.

| Provider | Dev (50) | Holdout (20) | Unseen (12) | Notes |
| --- | --- | --- | --- | --- |
| `mock` | — | — | — | Pipeline verification only (see `scripts/evaluate_extraction.py`) |
| `gemini` | *pending* | *pending* | *pending* | Pending live `GEMINI_API_KEY` evaluation |
