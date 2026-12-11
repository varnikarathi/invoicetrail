# InvoiceTrail

**Track unpaid, partly paid, and overdue invoices from emails and PDFs—with deterministic `Decimal` reconciliation, human review, and grounded Q&A.**

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Next.js 15](https://img.shields.io/badge/Next.js-15-000000?logo=nextdotjs&logoColor=white)](https://nextjs.org/)
[![Tests](https://img.shields.io/badge/pytest-52%20passed-2EA44F)](backend/tests)

InvoiceTrail separates **unstructured parsing** from **financial truth**. LLMs (`Mock`, local `Ollama`, or `Gemini`) only extract JSON into strict Pydantic schemas, route questions into a fixed SQL catalogue, or draft reminder wording. All balances, currency totals, sender trust checks, and invoice statuses are computed in plain Python using `Decimal` and `NUMERIC(12, 2)`.

---

## Screenshots

| Overview (`1280px`) | Review Queue (`1280px`) |
| --- | --- |
| ![Overview](docs/screenshots/overview_1280.png) | ![Review](docs/screenshots/review_1280.png) |

| Invoice Detail & Draft (`1280px`) | Ask (`1280px`) |
| --- | --- |
| ![Invoice Detail](docs/screenshots/detail_1280.png) | ![Ask](docs/screenshots/ask_1280.png) |

*(Mobile `375px` and `Invoices` screenshots are in [`docs/screenshots/`](docs/screenshots).)*

---

## Architecture

```mermaid
flowchart LR
    IN["Emails & PDFs\n(Synthetic / Gmail readonly)"] --> RED["PII Redaction\n(before remote LLM)"]
    RED --> EXT["Extraction -> Pydantic JSON\n(Mock / Ollama / Gemini)"]
    EXT --> TRUST["Sender Trust\n(From + SPF/DKIM/DMARC)"]
    TRUST --> REC["Plain-Python Decimal\nReconciliation"]
    REC --> DB[("PostgreSQL + pgvector\n(SQLite in offline tests)")]
    REC --> REV["Review Queue\n(Confirm / Reject)"]
    REV --> REC
    DB --> UI["Next.js UI\n(5 screens)"]
    DB --> ASK["Ask\n(6 SQL Queries + Vector Snippets)"]
    DB --> DRF["Reminder Drafts\n(DB-validated, never sent)"]
```

- **Extraction**: Raw text is isolated inside `<UNTRUSTED_DOCUMENT>` delimiters (inner tags escaped) and validated with `ExtractedDocument` (`extra="forbid"`, `Decimal` amounts, explicit `null`s).
- **Reconciliation (`reconcile.py`)**: Checks header-based sender trust first (spoofed payments go to `Review` and never change an overdue invoice's status), deduplicates by `payment_reference` (routing no-ref close-date duplicates to `Review`), sums partial payments, and tracks `balance_remaining` per currency (`USD`, `EUR`, `GBP` are never summed together).
- **Human Review (`/review`)**: Surfaces one uncertain match at a time with incoming email vs. candidate invoice evidence side by side; `Confirm`/`Reject` decisions persist across re-syncs.
- **Ask (`/ask`)**: Routes questions into 6 fixed parameterised SQL queries for exact numbers or cosine-similarity vector search over stored emails (returning quoted snippets with `[Unverified sender]` and `"stated in email"` labels).
- **Drafts & Sync**: Generates DB-validated reminder drafts (`draft` → `edited` → `approved`) with `Copy` and `mailto:` links (no auto-send), plus an idempotent CLI/APScheduler sync (`SYNC_ENABLED=false` by default).

---

## Quickstart

```powershell
# 1. Clone and configure
git clone https://github.com/varnikarathi/invoicetrail.git
cd invoicetrail
Copy-Item .env.example .env

# 2. (Optional) Start PostgreSQL + pgvector and apply backend/migrations/001..004
docker compose up -d

# 3. Backend (offline SQLite dev mode auto-seeds 60 fake emails + 10 PDFs)
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e "backend[dev]"
$env:PYTHONPATH = "backend"
$env:DATABASE_URL = "sqlite:///./invoicetrail_dev.db"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# 4. Frontend (new terminal)
cd frontend; npm install; npm run build; npm run start -- -p 3000
```

See [`.env.example`](.env.example) for all configuration flags (`LLM_PROVIDER`, `SEED_FAKE_DATA`, `SYNC_ENABLED`, `GMAIL_ENABLED`, `APP_ACCESS_TOKEN`).

---

## Measured Results (`2026-12-11`, `mock` provider)

| Check | Dataset | Result | Command |
| --- | --- | --- | --- |
| Backend test suite | 52 `pytest` tests (SQLite) | **52/52 passed** | `python -m pytest backend/tests -v` |
| Extraction (`dev` / `holdout`) | 50 dev / 20 holdout | **100.0% / 100.0%** | `python scripts/evaluate_extraction.py --provider mock` |
| Extraction (`unseen`) | 12 hand-written emails | **16.67% (2/12)** | `python scripts/evaluate_extraction.py --provider mock` |
| Extraction (`gemini`) | — | **Not measured** (no key) | `python scripts/evaluate_extraction.py --provider gemini` |
| Reconciliation | 34 synthetic invoices | **34/34 (100.0%)**, 8 review | `python scripts/evaluate_reconciliation.py` |
| Ask (`labelled` / `unseen`) | 18 labelled / 9 unseen | **18/18 (100%) / 1/9 (11.1%)** | `python scripts/evaluate_ask.py` |
| Playwright UI E2E | 5 screens @ `375px` & `1280px` | **Passed** (`scrollWidth <= innerWidth`) | `python scripts/test_ui_playwright.py` |

---

## Security & Limitations

- **Read-only Gmail & Privacy**: Optional Gmail import (`GMAIL_ENABLED=false` by default) uses `gmail.readonly` only, verifies `SPF`/`DKIM`/`DMARC`, redacts Luhn-valid cards/IBANs/account numbers before remote LLM calls, blocks remote LLMs unless `ALLOW_REAL_MAIL_TO_REMOTE_LLM=true` (**never send real financial emails to free LLM tiers**), and supports full data deletion via `POST /api/gmail/disconnect`.
- **Access Guard**: Set `APP_ACCESS_TOKEN` in production (alongside an HTTPS reverse proxy) to protect `/api/*` endpoints.
- **Limitations**: `MockLLMProvider` verifies pipeline plumbing, not real-world NLP/semantic quality; Docker was unavailable in this environment so Postgres/pgvector migrations were not run live (tests use SQLite + Python cosine similarity); single-user only with no bank feeds or auto-sending.

Further guides: [Gmail OAuth Setup](docs/GMAIL_SETUP.md) · [Private Email Labelling](docs/LABELLING.md) · [Phase Reports](docs/phase-reports/final.md)
