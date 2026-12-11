# InvoiceTrail — Final Project Report

## Summary
InvoiceTrail was built across 8 phases with deterministic plain-Python reconciliation (`Decimal` / `NUMERIC(12, 2)`), strict Pydantic validation, untrusted-data isolation, parameterised SQL + vector Ask routing, non-sending reminder drafts, optional read-only Gmail import with SPF/DKIM/DMARC + PII redaction, and a single-user `APP_ACCESS_TOKEN` guard.

## Final Verification Results (2026-12-11)
- **Backend tests**: `52 passed` (`pytest backend/tests -v`)
- **Frontend**: `tsc --noEmit` & `next build` passed
- **Playwright UI**: Passed at `375x812` and `1280x800` (`scrollWidth <= innerWidth`, keyboard, error states)
- **Extraction (mock)**: `dev` 100.0%, `holdout` 100.0%, `unseen` 16.67%; `gemini` not measured (no API key)
- **Reconciliation (mock)**: `34/34` (100.0%), 8 review items
- **Ask (mock)**: `labelled` 18/18 (100.0%), `unseen` 1/9 (11.11%)

## Known Gaps
1. Docker is not installed on this machine, so PostgreSQL + `pgvector` migrations (`001`–`004`) were not executed against a live Postgres container; tests ran on SQLite.
2. Live `GeminiLLMProvider` extraction/embedding accuracy and live Google OAuth token exchange were not run (no API key or real Gmail credentials).

## Manual Steps for You
1. **Make the GitHub repo private** at `https://github.com/varnikarathi/invoicetrail/settings` (it was created as public earlier).
2. **Create a throwaway Gmail account** and configure Google Cloud OAuth (`gmail.readonly` only, consent screen in Testing mode, redirect URI `http://localhost:8000/api/gmail/callback`) per `docs/GMAIL_SETUP.md`.
3. **Choose and configure your LLM provider** in `.env`: local `LLM_PROVIDER=ollama` (recommended for real financial email) or paid-tier `LLM_PROVIDER=gemini` with `GEMINI_API_KEY` and `ALLOW_REAL_MAIL_TO_REMOTE_LLM=true`.
4. **Hand-label 20–30 emails** in gitignored `data/private/` per `docs/LABELLING.md` and run `python scripts/evaluate_private.py`.
5. **Review and push** local commits to GitHub only when you are ready.
