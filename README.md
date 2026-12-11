# InvoiceTrail

InvoiceTrail is a single-user accounting tool that helps freelancers track which invoices are unpaid, partly paid, overdue, or flagged for review using invoice and payment emails and PDFs, with deterministic plain-Python reconciliation, human-in-the-loop review, parameterised Q&A, and non-sending reminder drafts.

## Architecture

```mermaid
flowchart LR
    subgraph Untrusted["Untrusted Input Boundary"]
        E["Emails (Fake / Gmail readonly)"]
        P["PDF Invoices"]
    end

    E --> R["PII Redaction (remote LLMs)"]
    P --> R
    R --> X["Extraction (Mock / Ollama / Gemini) -> Pydantic JSON"]
    X --> T["Header Trust Check (From + SPF/DKIM/DMARC)"]
    T --> REC["Plain-Python Decimal Reconciliation"]
    REC --> DB[("PostgreSQL + pgvector")]
    REC --> REV["Review Queue (Confirm / Reject)"]
    REV --> REC

    DB --> UI["Next.js UI (Overview, Invoices, Detail, Review, Ask)"]
    DB --> ASK["Ask (Fixed SQL Catalogue + Vector Snippets)"]
    DB --> DRF["Reminder Drafts (DB Figures Only, Never Sent)"]
    SYNC["CLI / APScheduler Sync (counts only)"] --> REC
```

## Setup (Windows & Docker)

### 1. Environment
Copy `.env.example` to `.env`:
```powershell
Copy-Item .env.example .env
```

### 2. Database (Docker Compose — PostgreSQL + pgvector)
```powershell
docker compose up -d
# Apply migrations in order:
# backend/migrations/001_initial.sql
# backend/migrations/002_embeddings.sql
# backend/migrations/003_reminders_sync.sql
# backend/migrations/004_gmail_import.sql
```
For local offline development without Docker, you can point `DATABASE_URL` at SQLite (`sqlite:///./invoicetrail_dev.db`).

### 3. Backend (Python 3.11+)
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e backend[dev]
$env:PYTHONPATH="backend"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### 4. Frontend (Next.js)
```powershell
cd frontend
npm install
npm run typecheck
npm run build
npm run start -- -p 3000
```

## Environment Variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | `postgresql+psycopg://invoicetrail:invoicetrail@localhost:5432/invoicetrail` | Database connection URL |
| `SEED_FAKE_DATA` | `true` | Auto-seed synthetic dataset when DB is empty (`false` in prod) |
| `LLM_PROVIDER` | `mock` | `mock`, `ollama` (local), or `gemini` (remote) |
| `GEMINI_API_KEY` | *(empty)* | Gemini API key (only when `LLM_PROVIDER=gemini`) |
| `GEMINI_LLM_MODEL` | `gemini-2.5-flash` | Gemini model for extraction/routing/draft wording |
| `GEMINI_EMBEDDING_MODEL` | `text-embedding-004` | Gemini embedding model |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Local Ollama server URL |
| `OLLAMA_LLM_MODEL` | `llama3.2` | Local Ollama LLM model |
| `OLLAMA_EMBEDDING_MODEL` | `nomic-embed-text` | Local Ollama embedding model |
| `TRUSTED_SENDER_DOMAINS` | *(synthetic list)* | Comma-separated trusted sender domains |
| `TRUSTED_CLIENT_DOMAINS` | *(synthetic list)* | Allowlisted client domains for Gmail import |
| `TRUSTED_PAYMENT_NOTIFIER_DOMAINS` | `freelancer.example` | Allowlisted payment-notifier domains for Gmail import |
| `GMAIL_ENABLED` | `false` | Enable read-only Gmail import (`false` by default) |
| `ALLOW_REAL_MAIL_TO_REMOTE_LLM` | `false` | Explicit confirmation before sending Gmail mail to remote LLM |
| `GMAIL_QUERY` | `newer_than:90d label:invoices` | Gmail search query filter |
| `GMAIL_CLIENT_ID` | *(empty)* | Google OAuth client ID |
| `GMAIL_CLIENT_SECRET` | *(empty)* | Google OAuth client secret |
| `GMAIL_REDIRECT_URI` | `http://localhost:8000/api/gmail/callback` | OAuth callback URL |
| `GMAIL_TOKEN_PATH` | `~/.config/invoicetrail/gmail_token.json` | Outside-repo OAuth token path |
| `SYNC_ENABLED` | `false` | Enable APScheduler background sync (`false` by default) |
| `SYNC_INTERVAL_MINUTES` | `60` | Background sync interval in minutes |
| `APP_ACCESS_TOKEN` | *(empty)* | Shared bearer/header token for `/api/*` (required in prod) |
| `NEXT_PUBLIC_API_URL` | `http://localhost:8000` | Backend URL for Next.js frontend |

## Running Tests, Evaluations & Playwright

```powershell
# Backend unit & API tests (52 tests)
.\.venv\Scripts\python.exe -m pytest backend\tests -v

# Extraction evaluation (dev / holdout / unseen)
.\.venv\Scripts\python.exe scripts\evaluate_extraction.py --provider mock

# Reconciliation regression check
.\.venv\Scripts\python.exe scripts\evaluate_reconciliation.py

# Ask routing & answer evaluation
.\.venv\Scripts\python.exe scripts\evaluate_ask.py

# Frontend typecheck, build, and Playwright (with servers running on :8000 and :3000)
cd frontend; npm run typecheck; npm run build
.\.venv\Scripts\python.exe scripts\test_ui_playwright.py
```

## Measured Results

All numbers below were measured locally on `2026-12-11` (offline `mock` provider; no live Gemini API key was used):

| Check | Provider | Dataset | Result | Command |
| --- | --- | --- | --- | --- |
| Extraction (`dev`) | `mock` | 50 synthetic items | 100.0% exact record | `python scripts/evaluate_extraction.py --provider mock` |
| Extraction (`holdout`) | `mock` | 20 synthetic items | 100.0% exact record | `python scripts/evaluate_extraction.py --provider mock` |
| Extraction (`unseen`) | `mock` | 12 hand-written emails | 16.67% exact record | `python scripts/evaluate_extraction.py --provider mock` |
| Extraction (`gemini`) | `gemini` | — | **not measured** (no API key) | `python scripts/evaluate_extraction.py --provider gemini` |
| Reconciliation | `mock` | 34 synthetic invoices | 34/34 (100.0%), 8 review items | `python scripts/evaluate_reconciliation.py` |
| Ask (`labelled`) | `mock` | 18 questions (incl. 4 adversarial) | 18/18 (100.0%) | `python scripts/evaluate_ask.py` |
| Ask (`unseen`) | `mock` | 9 unseen questions | 1/9 (11.11%) | `python scripts/evaluate_ask.py` |
| Backend test suite | `mock` | 52 pytest tests | 52/52 passed | `python -m pytest backend/tests -v` |
| Playwright UI suite | — | 5 screens @ 375px & 1280px | Passed (`scrollWidth <= innerWidth`) | `python scripts/test_ui_playwright.py` |

## Screenshots

- Overview (desktop): [overview_1280.png](file:///c:/Users/ASUS/Desktop/finscraper/invoicetrail/docs/screenshots/overview_1280.png) · Mobile: [overview_375.png](file:///c:/Users/ASUS/Desktop/finscraper/invoicetrail/docs/screenshots/overview_375.png)
- Invoices (desktop): [invoices_1280.png](file:///c:/Users/ASUS/Desktop/finscraper/invoicetrail/docs/screenshots/invoices_1280.png) · Mobile: [invoices_375.png](file:///c:/Users/ASUS/Desktop/finscraper/invoicetrail/docs/screenshots/invoices_375.png)
- Invoice detail (desktop): [detail_1280.png](file:///c:/Users/ASUS/Desktop/finscraper/invoicetrail/docs/screenshots/detail_1280.png) · Mobile: [detail_375.png](file:///c:/Users/ASUS/Desktop/finscraper/invoicetrail/docs/screenshots/detail_375.png)
- Review (desktop): [review_1280.png](file:///c:/Users/ASUS/Desktop/finscraper/invoicetrail/docs/screenshots/review_1280.png) · Mobile: [review_375.png](file:///c:/Users/ASUS/Desktop/finscraper/invoicetrail/docs/screenshots/review_375.png)
- Ask (desktop): [ask_1280.png](file:///c:/Users/ASUS/Desktop/finscraper/invoicetrail/docs/screenshots/ask_1280.png) · Mobile: [ask_375.png](file:///c:/Users/ASUS/Desktop/finscraper/invoicetrail/docs/screenshots/ask_375.png)

## Limitations

- **Mock extraction & embeddings**: `MockLLMProvider` uses regexes and token-hash embeddings to verify pipeline plumbing only; it does not represent real-world extraction or semantic search quality (as shown by 16.67% on `unseen` emails and 11.11% on `unseen` Ask questions).
- **Synthetic data**: All 60 emails, 10 PDFs, and 12 unseen emails are generated/fake; real-mail accuracy is unknown until measured on `data/private/` via `scripts/evaluate_private.py`.
- **SQLite vs. PostgreSQL**: Docker was not available in this environment, so `001`–`004` migrations and `pgvector` `VECTOR(768)` queries were not executed against a live PostgreSQL container; offline tests run against SQLite with a Python cosine-similarity fallback.
- **Scope**: Single-user only; no bank connections, no tax filing, and no automatic email sending.

## Security

- **Untrusted content**: Email and PDF text is isolated inside `<UNTRUSTED_DOCUMENT>` delimiters (with inner tags escaped), validated via strict Pydantic schemas, and never executed as instructions or SQL.
- **Header-based trust**: Reconciliation checks raw `From` headers (ignoring display names) and, for Gmail, `Authentication-Results` (`SPF`, `DKIM`, `DMARC`) against separate client and payment-notifier allowlists.
- **No send capability**: Approval only updates `ReminderDraft.status`; no Gmail send/modify/delete scope or endpoint exists.
- **Privacy & redaction**: Free LLM tiers must **not** receive real financial email. `redact_sensitive_text` strips Luhn-valid card numbers, IBANs, account numbers, and long digit strings before remote LLM calls, and Gmail import refuses remote LLMs unless `ALLOW_REAL_MAIL_TO_REMOTE_LLM=true`.
- **Token storage & deletion**: OAuth tokens are stored outside the repository (`GMAIL_TOKEN_PATH`), never in the database or logs. `POST /api/gmail/disconnect` deletes the token and all Gmail-imported records.
- **Access guard**: Set `APP_ACCESS_TOKEN` in production to require `Authorization: Bearer` / `X-Access-Token` on all `/api/*` endpoints (except `/api/health`).

## Deployment Steps (Not Executed)

1. Provision a PostgreSQL 16 + `pgvector` database (e.g. via `docker compose up -d db`) and apply `backend/migrations/001_initial.sql` through `004_gmail_import.sql`.
2. Set production env vars in a secret manager / `.env` outside git: `SEED_FAKE_DATA=false`, `SYNC_ENABLED=false` (or `true` if desired), `GMAIL_ENABLED=false` (enable only after OAuth setup), and a strong random `APP_ACCESS_TOKEN`.
3. Place the app behind an HTTPS reverse proxy (Caddy/Nginx) with single-user authentication (Basic Auth / OAuth proxy) in front of both Next.js and FastAPI—do **not** expose the app publicly without authentication.
4. Schedule automated `pg_dump` backups of the PostgreSQL database.
