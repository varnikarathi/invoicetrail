# Phase 7 Report — Optional Read-Only Gmail Import

## Tests & Evaluations Run
- `pytest backend/tests -v`: **51 passed in 6.83s** (including `test_gmail.py`: `Authentication-Results` SPF/DKIM/DMARC + dual allowlists, Luhn card/IBAN/account redaction before remote Gemini calls, mocked `OllamaLLMProvider`, remote-LLM block without `ALLOW_REAL_MAIL_TO_REMOTE_LLM=true`, incremental `historyId` sync, Sent mail as `outgoing`, prompt-injection resistance, disconnect & delete all Gmail data, and source-code scan confirming zero Gmail send/modify/delete calls).
- `scripts/check_staged_secrets.py`: verifies staged files contain no `.env`, credentials, tokens, `*.db`, `.venv`, `node_modules`, `.next`, or `data/private/`.

## Key Code
- `backend/migrations/004_gmail_import.sql`, `backend/app/services/gmail.py`, `backend/app/api/gmail.py`
- `backend/app/services/sender_trust.py`: `parse_authentication_results` & `is_trusted_gmail_sender`
- `backend/app/providers/ollama.py` & `backend/app/services/redaction.py`
- `scripts/evaluate_private.py`, `scripts/check_staged_secrets.py`, `docs/LABELLING.md`, `docs/GMAIL_SETUP.md`
- `frontend/src/app/page.tsx`: Gmail import settings section on Overview

## How to Try It
```powershell
.\.venv\Scripts\python.exe -m pytest backend\tests\test_gmail.py -v
```
See [docs/GMAIL_SETUP.md](file:///c:/Users/ASUS/Desktop/finscraper/invoicetrail/docs/GMAIL_SETUP.md) for manual OAuth setup.

## Known Gaps
- Tested with a fake `GmailClient` and mocked HTTP responses; live Google OAuth callback exchange was not run without real credentials.
