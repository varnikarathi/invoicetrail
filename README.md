# InvoiceTrail

InvoiceTrail helps freelancers see which invoices are unpaid, partly paid, overdue, or in need of review using invoice and payment emails.

## Extraction accuracy

The offline mock provider (`LLM_PROVIDER=mock`) verifies the extraction, validation, and evaluation pipeline; its accuracy numbers do **not** represent real-world extraction quality on varied email formats.

| Provider | Dev (50) | Holdout (20) | Unseen (12) | Notes |
| --- | --- | --- | --- | --- |
| `mock` | — | — | — | Pipeline verification only (see `scripts/evaluate_extraction.py`) |
| `gemini` | *pending* | *pending* | *pending* | Pending live `GEMINI_API_KEY` evaluation |

## Reconciliation results

Running `scripts/evaluate_reconciliation.py` on the 70-item synthetic dataset yields **34/34 (100.0%)** invoice status matches with 8 items routed to Review. This is a deterministic regression check on generated data, not a real-world accuracy figure.

## Limitations

- **Test database**: The `pytest` suite runs against in-memory SQLite (`sqlite:///:memory:`) rather than a live PostgreSQL + `pgvector` container, so PostgreSQL-specific DDL in `backend/migrations/001_initial.sql` (such as `JSONB`, `CREATE EXTENSION vector`, and `TIMESTAMPTZ`) is not exercised during offline unit tests.
