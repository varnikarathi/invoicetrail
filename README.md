# InvoiceTrail

**Deterministic invoice reconciliation, human-in-the-loop payment review, and grounded financial Q&A for freelancers.**

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Next.js 15](https://img.shields.io/badge/Next.js-15-000000?logo=nextdotjs&logoColor=white)](https://nextjs.org/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.7-3178C6?logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![PostgreSQL + pgvector](https://img.shields.io/badge/PostgreSQL-16%20%2B%20pgvector-4169E1?logo=postgresql&logoColor=white)](https://github.com/pgvector/pgvector)
[![Backend Tests](https://img.shields.io/badge/pytest-52%20passed-2EA44F)](backend/tests)

**Project status:** Complete 8-phase implementation with 52 passing backend tests, Playwright responsive UI verification (`375px` and `1280px`), and offline/CI-ready mock LLM & embedding pipelines.

---

## 1. Project Overview

InvoiceTrail is a single-user accounting workbench that ingests invoice PDFs and payment/invoice emails, extracts structured fields into strict Pydantic schemas, reconciles balances using **deterministic plain-Python `Decimal` rules** (never an LLM), routes ambiguous or spoofed payments to a persistent human review queue, answers natural-language questions via **fixed parameterised SQL + vector email search**, and drafts non-sending overdue payment reminders.

Unlike "AI wrapper" apps that let an LLM decide whether an invoice is paid or write raw SQL, InvoiceTrail enforces a strict boundary: **models parse unstructured text; deterministic code owns all financial state, trust checks, and arithmetic.**

---

## 2. Problem Statement & Solution

### The Problem
Freelancers typically track invoices and payments across scattered PDFs, bank alerts, client remittance emails, and spreadsheets. Partial installments, missing invoice numbers, duplicate bank notifications, multi-currency billing, and spoofed payment emails make manual tracking error-prone—while blindly automating accounting with an LLM risks hallucinated totals, prompt injection, and silent financial errors.

### The Solution
InvoiceTrail separates **unstructured parsing** from **financial truth**:
1. **Extract**: Parse emails and PDFs into a strict `ExtractedDocument` schema (`Decimal` amounts, ISO dates, explicit `null`s).
2. **Verify Trust**: Check raw `From` headers (ignoring display names) and `Authentication-Results` (`SPF`, `DKIM`, `DMARC`) against allowlisted domains.
3. **Reconcile Deterministically**: Apply ordered plain-Python `Decimal` rules to compute `paid`, `partly_paid`, `overdue`, `unpaid`, and `review` states.
4. **Review & Persist**: Route untrusted senders, missing invoice numbers, currency mismatches, overpayments, and no-reference close-date duplicates to a side-by-side Review queue whose `Confirm`/`Reject` decisions persist across syncs.
5. **Query & Follow Up**: Answer questions using a fixed 6-query SQL catalogue + cosine-similarity email snippets, and generate DB-validated reminder drafts that the app never sends automatically.

---

## 3. Key Features

- **Multi-Provider Extraction (`Mock`, `Ollama`, `Gemini`)**: Env-configured LLM and embedding providers with `<UNTRUSTED_DOCUMENT>` delimiter isolation and strict `extra="forbid"` Pydantic validation.
- **Plain-Python `Decimal` Reconciliation**: Exact `NUMERIC(12, 2)` arithmetic, multi-currency separation (`USD`, `EUR`, `GBP` never summed together), partial payment summation, and `balance_remaining` overdue tracking.
- **Spoofing & Prompt-Injection Defense**: Header-only domain allowlists, `SPF`/`DKIM`/`DMARC` verification, delimiter-escape neutralization, and side-effect-free extraction.
- **Persistent Human-in-the-Loop Review**: One item at a time with incoming email vs. candidate invoice side by side, untrusted-sender warning banner, and persistent `Confirm`/`Reject` decisions.
- **Grounded `Ask` Interface**: Fixed parameterised SQL query catalogue for numbers + model-isolated vector search for email snippets, with clickable source citations and a 300-character limit.
- **Non-Sending Reminder Drafts & Sync**: DB-validated reminder drafts (`draft` → `edited` → `approved`) with `Copy` and `mailto:` links, CLI sync (`python -m app.jobs.sync`), and optional APScheduler runner (`SYNC_ENABLED=false` by default).
- **Optional Read-Only Gmail Import**: `gmail.readonly` OAuth2 scope only, incremental `historyId` sync, Luhn-checked PII redaction before remote LLM calls, and one-click disconnect & data deletion.

---

## 4. Application Screenshots

All 5 screens are verified via Playwright at both desktop (`1280×800`) and mobile (`375×812`) viewports with `document.documentElement.scrollWidth <= window.innerWidth`.

### Overview (Desktop & Mobile)
| Desktop (`1280px`) | Mobile (`375px`) |
| --- | --- |
| ![Overview Desktop](docs/screenshots/overview_1280.png) | ![Overview Mobile](docs/screenshots/overview_375.png) |

### Invoices & Invoice Detail
| Invoices (`1280px`) | Invoice Detail with Reminder Draft (`1280px`) |
| --- | --- |
| ![Invoices Desktop](docs/screenshots/invoices_1280.png) | ![Invoice Detail Desktop](docs/screenshots/detail_1280.png) |

### Human Review Queue & Grounded Ask
| Review Queue (`1280px`) | Ask (`1280px`) |
| --- | --- |
| ![Review Desktop](docs/screenshots/review_1280.png) | ![Ask Desktop](docs/screenshots/ask_1280.png) |

---

## 5. System Architecture

```mermaid
flowchart LR
    subgraph Untrusted["Untrusted Input Boundary"]
        E["Emails (Synthetic / Gmail readonly)"]
        P["PDF Invoices"]
    end

    E --> RED["PII Redaction (before remote LLM)"]
    P --> RED
    RED --> EXT["Extraction (Mock / Ollama / Gemini)\n<UNTRUSTED_DOCUMENT> + Pydantic"]
    EXT --> TRUST["Header Trust Check\nFrom + SPF/DKIM/DMARC"]
    TRUST --> REC["Plain-Python Decimal Reconciliation\n(Rules 1-6, Deduplication)"]
    REC --> DB[("PostgreSQL + pgvector\n(SQLite fallback in offline tests)")]
    REC --> REV["Review Queue\n(Confirm / Reject persisted)"]
    REV --> REC

    DB --> UI["Next.js App Router UI\n(Overview, Invoices, Detail, Review, Ask)"]
    DB --> ASK["Ask Router\nFixed SQL Catalogue + Vector Snippets"]
    DB --> DRF["Reminder Drafts\nDB-Validated, Never Sent"]
    SYNC["CLI / APScheduler Sync\n(counts-only logging)"] --> REC
```

---

## 6. Technology Stack

| Layer | Technology | Role |
| --- | --- | --- |
| **Frontend** | Next.js 15 (App Router), React 19, TypeScript, Tailwind CSS | 5-screen accounting UI (`Overview`, `Invoices`, `Invoice detail`, `Review`, `Ask`) |
| **Backend** | Python 3.11+, FastAPI, Pydantic v2, SQLAlchemy 2.0 | REST API, strict schema validation, reconciliation, Ask, drafts, sync |
| **Database** | PostgreSQL 16 + `pgvector` (Docker Compose), SQLite (offline tests) | `NUMERIC(12, 2)` financial storage, `VECTOR(768)` / JSON embeddings |
| **LLM & Embeddings** | Gemini API (`httpx`), Ollama (local), `MockLLMProvider` (offline) | Document extraction, Ask routing, reminder wording, text embeddings |
| **Scheduling** | APScheduler (`BackgroundScheduler`) + CLI (`python -m app.jobs.sync`) | Optional periodic extraction, reconciliation, and draft generation |
| **Testing & QA** | `pytest`, `httpx.ASGITransport`, Playwright, `tsc` | 52 backend tests, extraction/reconciliation/Ask evals, 375px/1280px E2E |

---

## 7. Detailed Technical Architecture

- **Backend Layout (`backend/app/`)**:
  - `config.py`: `Pydantic BaseSettings` loading all env flags (`LLM_PROVIDER`, `SEED_FAKE_DATA`, `SYNC_ENABLED`, `GMAIL_ENABLED`, `APP_ACCESS_TOKEN`, allowlists).
  - `models.py`: `SourceDocument`, `Invoice`, `Payment`, `ReviewItem`, `ReminderDraft`, `SyncRun`, `GmailSyncState`.
  - `providers/`: `LLMProvider` interface (`base.py`) with `MockLLMProvider`, `OllamaLLMProvider`, and `GeminiLLMProvider`.
  - `services/`: `extraction.py`, `sender_trust.py`, `reconcile.py`, `embeddings.py`, `ask.py`, `reminders.py`, `redaction.py`, `gmail.py`, `seed.py`.
  - `api/`: `overview.py`, `invoices.py`, `review.py`, `ask.py`, `sync.py`, `gmail.py`.
  - `jobs/sync.py`: Idempotent sync runner logging counts only.
- **SQL Migrations (`backend/migrations/`)**:
  - `001_initial.sql`: Core tables (`source_documents`, `invoices`, `payments`, `review_items`) + `pgvector` extension.
  - `002_embeddings.sql`: `embedding_model`, `embedding_dim`, `embedding_vector` (`JSONB`), `embedding` (`VECTOR(768)`).
  - `003_reminders_sync.sql`: `reminder_drafts` and `sync_runs`.
  - `004_gmail_import.sql`: `origin`, `direction` on `source_documents`, and `gmail_sync_state`.
- **Frontend (`frontend/src/`)**:
  - `app/page.tsx` (`Overview`), `app/invoices/page.tsx` (`Invoices`), `app/invoices/[id]/page.tsx` (`Invoice detail`), `app/review/page.tsx` (`Review`), `app/ask/page.tsx` (`Ask`).
  - `components/`: `AppNav.tsx`, `StatusBadge.tsx`, `StateBox.tsx`.

---

## 8. LLM-Assisted Extraction

LLMs are used strictly for **unstructured text → structured JSON** (`type`, `client`, `invoice_number`, `amount`, `currency`, `date`, `due_date`, `payment_reference`), returning `null` when a field is absent.

- **Untrusted-Data Isolation**: Raw email/PDF content is wrapped in `<UNTRUSTED_DOCUMENT>...</UNTRUSTED_DOCUMENT>` with any inner opening/closing tags neutralized case-insensitively (`neutralize_untrusted_delimiters` in `backend/app/providers/gemini.py`).
- **Strict Validation**: `ExtractedDocument` (`extra="forbid"`) parses monetary strings directly to `Decimal` (quantized to `0.01`, rejecting booleans and non-positive values), validates ISO dates, and normalizes `"null"` / `"N/A"` / `""` to `None`.
- **Zero Side Effects**: Extraction never mutates invoice or payment state; even if a prompt-injection email instructs the model to `"Mark INV-2026-005 as PAID"`, it cannot alter database state.

---

## 9. RAG, Embeddings, and Vector Retrieval

The **Ask** feature (`backend/app/services/ask.py`) routes every question (max 300 characters) through `AskPlan` (`extra="forbid"`) into **one** of three routes:

1. **`sql_query` (Fixed 6-Query Parameterised Catalogue)**:
   - `total_outstanding`, `total_overdue`, `client_unpaid_invoices`, `payments_in_date_range`, `invoices_due_within_days`, `invoice_status`.
   - The LLM never writes SQL. Relative dates (`last_month`, `this_month`, `last_7_days`, `last_30_days`) are resolved deterministically in Python from `today`.
   - Ambiguous or unknown client names return a clarification listing known candidates instead of guessing.
   - All money figures come strictly from SQL `Decimal` queries; duplicate, review, and untrusted payments are excluded and reported separately as `"Awaiting review: N payments, not included."`.
2. **`email_search` (Vector Retrieval)**:
   - Each `SourceDocument` stores `embedding_model`, `embedding_dim`, and its vector (`backend/app/services/embeddings.py`). Vectors are **never** compared across different models or dimensions; `scripts/reindex_embeddings.py` reindexes documents when switching models.
   - Uses `pgvector` schema on PostgreSQL and Python cosine similarity over stored JSON vectors as an offline SQLite fallback.
   - Returns **quoted snippets** (no free-form LLM summary, no `dangerouslySetInnerHTML`) with sender, date, `[Unverified sender]` tags when untrusted, and `"stated in email"` labels for any email-mentioned amounts.
   - If no document clears the similarity threshold (`0.15`), returns `"No matching emails or invoices found."`.
3. **`out_of_scope`**: Politely refuses non-accounting or SQL-injection prompts.

---

## 10. Deterministic Payment Reconciliation

Reconciliation (`backend/app/services/reconcile.py`) runs in pure Python using `Decimal` arithmetic in a strict priority order:

1. **Rule 1 — Untrusted Sender First**: Checks the raw `From` header via `email.utils.parseaddr` (discarding display names) against `TRUSTED_SENDER_DOMAINS` (exact or true subdomain match—rejecting lookalikes and suffix/prefix spoofs). Untrusted payments go to `Review` (`is_untrusted_sender=True`) and **never** alter an invoice's status (an overdue invoice remains overdue).
2. **Rule 6 — Deduplication**:
   - With `payment_reference`: deduplicates by SHA-256 of `(payment_reference, amount, currency, invoice_number)`; duplicate alerts are marked `is_duplicate=True` (`status="duplicate"`) and never summed.
   - Without `payment_reference`: same-client, same-amount, same-currency payments for the same/unspecified invoice within 3 days are routed to `Review` (`possible_duplicate_no_ref`).
3. **Rule 2 & 3 — Full & Partial Payments**: Same `invoice_number` and `currency` sum non-duplicate applied payments: `paid_sum == amount` → `paid`; `0 < paid_sum < amount` → `partly_paid` (and `is_overdue=True` with `days_overdue` if `today > due_date`, counting only `balance_remaining` in overdue totals).
4. **Rule 4 — Uncertain Matches**: Missing invoice numbers matching client + amount, currency mismatches, or overpayments (`paid_sum > amount`) route to `Review`.
5. **Rule 5 — Unpaid / Overdue**: No applied payments and `today > due_date` → `overdue`; otherwise `unpaid`.

---

## 11. Human-in-the-Loop Review

Uncertain matches and untrusted payment notifications land in the **Review** queue (`/review`):
- Displays **one item at a time** with the exact reason, an explicit red warning banner for untrusted senders, and **Incoming email** vs. **Candidate invoice** evidence side by side.
- `Confirm` and `Reject` decisions (`apply_review_decision`) are persisted in `review_items` (`decision`, `decided_at`) so re-running sync or `reconcile_all` never overwrites human decisions.

---

## 12. Gmail OAuth & Synchronization

Optional read-only Gmail integration (`backend/app/services/gmail.py`, **off by default** via `GMAIL_ENABLED=false`):
- **Read-Only Scope**: Requests `https://www.googleapis.com/auth/gmail.readonly` only. A source-code scan test (`test_source_code_never_imports_or_calls_gmail_send_modify_delete`) enforces that no Gmail send/modify/delete calls exist anywhere in `backend/app/`.
- **Incremental & Idempotent**: Queries `GMAIL_QUERY` (`newer_than:90d label:invoices`), tracks `historyId` in `gmail_sync_state`, deduplicates by `gmail:{message_id}`, and marks `SENT` emails as `direction="outgoing"`.
- **Dual Allowlist + Header Auth**: `is_trusted_gmail_sender` requires both an allowlisted domain (`TRUSTED_CLIENT_DOMAINS` / `TRUSTED_PAYMENT_NOTIFIER_DOMAINS`) and passing `Authentication-Results` (`SPF`, `DKIM`/`DMARC`). Missing headers = untrusted.
- **Disconnect & Delete**: `POST /api/gmail/disconnect` deletes the local token file and removes all Gmail-origin documents, embeddings, invoices, payments, review items, and drafts.

See [docs/GMAIL_SETUP.md](docs/GMAIL_SETUP.md) for manual Google Cloud OAuth setup with a throwaway account.

---

## 13. Security & Privacy

- **PII Redaction Before Remote LLMs**: `backend/app/services/redaction.py` redacts Luhn-verified card numbers (`[REDACTED_CARD]`), IBANs (`[REDACTED_IBAN]`), account numbers (`[REDACTED_ACCOUNT]`), and long digit strings (`[REDACTED_DIGITS]`) before any `GeminiLLMProvider` extraction or embedding call.
- **Remote LLM Guard**: When `GMAIL_ENABLED=true` and `LLM_PROVIDER` is remote (not `mock` or `ollama`), import is blocked unless `ALLOW_REAL_MAIL_TO_REMOTE_LLM=true` is explicitly set. **Never send real financial emails to free LLM tiers.**
- **Token & Secret Hygiene**: OAuth tokens live outside the repo (`GMAIL_TOKEN_PATH`). `scripts/check_staged_secrets.py` blocks commits containing `.env`, `credentials*.json`, `token*.json`, `*.db`, `.venv/`, `node_modules/`, `.next/`, or `data/private/`.
- **Single-User Access Guard**: Setting `APP_ACCESS_TOKEN` requires `Authorization: Bearer <token>` or `X-Access-Token: <token>` (checked via `secrets.compare_digest`) on all `/api/*` endpoints except `/api/health`.
- **No Auto-Send**: Reminder drafts (`backend/app/services/reminders.py`) validate that only DB amounts appear in the body and provide `Copy` + `mailto:` links—the app never sends email itself.

---

## 14. Installation & Setup

### Prerequisites
- Python 3.11+
- Node.js 20+
- Optional: Docker Desktop (for PostgreSQL 16 + `pgvector`), Ollama (for local LLM)

### Step-by-Step Setup (Windows PowerShell)

```powershell
# 1. Clone and configure environment
git clone https://github.com/varnikarathi/invoicetrail.git
cd invoicetrail
Copy-Item .env.example .env

# 2. (Optional) Start PostgreSQL + pgvector via Docker Compose and apply migrations 001-004
docker compose up -d

# 3. Backend setup & run (uses SQLite if DATABASE_URL=sqlite:///./invoicetrail_dev.db)
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e "backend[dev]"
$env:PYTHONPATH = "backend"
$env:DATABASE_URL = "sqlite:///./invoicetrail_dev.db"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# 4. Frontend setup & run (new terminal)
cd frontend
npm install
npm run typecheck
npm run build
npm run start -- -p 3000
```

Open `http://localhost:3000` in your browser.

---

## 15. Environment Variables

| Variable | Default | Description |
| --- | --- | --- |
| `DATABASE_URL` | `postgresql+psycopg://invoicetrail:invoicetrail@localhost:5432/invoicetrail` | Database connection string |
| `SEED_FAKE_DATA` | `true` | Auto-seed synthetic dataset on empty DB (`false` in prod) |
| `LLM_PROVIDER` | `mock` | `mock`, `ollama` (local), or `gemini` (remote) |
| `GEMINI_API_KEY` | *(empty)* | Gemini API key (paid tier recommended for real mail) |
| `GEMINI_LLM_MODEL` | `gemini-2.5-flash` | Gemini model for extraction, routing, and wording |
| `GEMINI_EMBEDDING_MODEL` | `text-embedding-004` | Gemini embedding model |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Local Ollama server URL |
| `OLLAMA_LLM_MODEL` | `llama3.2` | Local Ollama model for extraction/routing |
| `OLLAMA_EMBEDDING_MODEL` | `nomic-embed-text` | Local Ollama embedding model |
| `TRUSTED_SENDER_DOMAINS` | *(synthetic list)* | Base trusted sender domain allowlist |
| `TRUSTED_CLIENT_DOMAINS` | *(synthetic list)* | Allowlisted client domains for Gmail import |
| `TRUSTED_PAYMENT_NOTIFIER_DOMAINS` | `freelancer.example` | Allowlisted payment-notifier domains for Gmail import |
| `GMAIL_ENABLED` | `false` | Enable optional read-only Gmail import |
| `ALLOW_REAL_MAIL_TO_REMOTE_LLM` | `false` | Explicit opt-in required for remote LLM on Gmail data |
| `GMAIL_QUERY` | `newer_than:90d label:invoices` | Gmail search filter |
| `GMAIL_CLIENT_ID` | *(empty)* | Google OAuth 2.0 client ID |
| `GMAIL_CLIENT_SECRET` | *(empty)* | Google OAuth 2.0 client secret |
| `GMAIL_REDIRECT_URI` | `http://localhost:8000/api/gmail/callback` | OAuth callback URL |
| `GMAIL_TOKEN_PATH` | `~/.config/invoicetrail/gmail_token.json` | Outside-repo OAuth token storage path |
| `SYNC_ENABLED` | `false` | Enable APScheduler periodic sync |
| `SYNC_INTERVAL_MINUTES` | `60` | Sync interval in minutes |
| `APP_ACCESS_TOKEN` | *(empty)* | Shared bearer/header token for `/api/*` (set in prod) |
| `NEXT_PUBLIC_API_URL` | `http://localhost:8000` | Backend base URL for Next.js |

---

## 16. API Documentation

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | Health check (exempt from `APP_ACCESS_TOKEN`) |
| `GET` | `/api/overview` | Currency-separated outstanding/overdue totals, attention list, `last_sync` |
| `GET` | `/api/invoices` | List invoices with `status` filter and `q` search |
| `GET` | `/api/invoices/{invoice_id}` | Invoice detail, payment history, source docs, draft & eligibility |
| `POST` | `/api/invoices/{invoice_id}/reminder-draft` | Generate or regenerate DB-validated reminder draft |
| `PATCH` | `/api/invoices/{invoice_id}/reminder-draft` | Save edited subject/body (`status="edited"`) |
| `POST` | `/api/invoices/{invoice_id}/reminder-draft/approve` | Mark draft approved (`status="approved"`, never sends) |
| `GET` | `/api/review` | List pending review items with email & candidate invoice evidence |
| `POST` | `/api/review/{review_id}/decision` | Persist `confirmed` or `rejected` and re-run reconciliation |
| `POST` | `/api/ask` | Answer question via `AskPlan` → fixed SQL catalogue or vector search |
| `POST` | `/api/sync` | Trigger idempotent sync run (`SyncRun`) |
| `GET` | `/api/gmail/status` | Gmail enabled/connected state and remote-LLM privacy warning |
| `GET` | `/api/gmail/connect-url` | Build `gmail.readonly` OAuth authorization URL |
| `POST` | `/api/gmail/disconnect` | Remove local token and delete all Gmail-imported records |

---

## 17. Testing & Evaluation Results

All results below were measured directly on `2026-12-11`:

| Suite / Benchmark | Provider | Dataset | Measured Result | Command |
| --- | --- | --- | --- | --- |
| **Backend Test Suite** | `mock` | 52 `pytest` tests (SQLite) | **52/52 passed** (`6.20s`) | `python -m pytest backend/tests -v` |
| **Extraction (`dev`)** | `mock` | 50 synthetic items | **50/50 (100.0%)** exact record | `python scripts/evaluate_extraction.py --provider mock` |
| **Extraction (`holdout`)** | `mock` | 20 differently worded items | **20/20 (100.0%)** exact record | `python scripts/evaluate_extraction.py --provider mock` |
| **Extraction (`unseen`)** | `mock` | 12 hand-written awkward emails | **2/12 (16.67%)** exact record | `python scripts/evaluate_extraction.py --provider mock` |
| **Extraction (`gemini`)** | `gemini` | — | **Not measured** (no API key) | `python scripts/evaluate_extraction.py --provider gemini` |
| **Reconciliation Regression** | `mock` | 34 synthetic invoices | **34/34 (100.0%)**, 8 review items | `python scripts/evaluate_reconciliation.py` |
| **Ask (`labelled`)** | `mock` | 18 questions (incl. 4 adversarial) | **18/18 (100.0%)** | `python scripts/evaluate_ask.py` |
| **Ask (`unseen`)** | `mock` | 9 unseen questions | **1/9 (11.11%)** | `python scripts/evaluate_ask.py` |
| **Frontend Typecheck & Build** | — | Next.js 15 App Router | **Passed** (`0` errors) | `cd frontend && npm run typecheck && npm run build` |
| **Playwright UI E2E** | — | 5 screens @ `375px` & `1280px` | **Passed** (`scrollWidth <= innerWidth`) | `python scripts/test_ui_playwright.py` |

To evaluate your own labelled emails locally (gitignored in `data/private/`), see [docs/LABELLING.md](docs/LABELLING.md) and run `python scripts/evaluate_private.py`.

---

## 18. Known Limitations

- **Offline Mock Baseline**: `MockLLMProvider` uses regexes and token-hash embeddings to verify pipeline plumbing; it does not represent real-world NLP or semantic search quality (evidenced by `2/12` on unseen emails and `1/9` on unseen Ask questions).
- **Synthetic Training/Eval Data**: The 60 emails, 10 PDFs, and 12 unseen emails are synthetic; real-world accuracy is unmeasured until evaluated on `data/private/`.
- **SQLite Test Execution vs. PostgreSQL**: Docker was not available in the build environment, so migrations `001`–`004` and `pgvector` `VECTOR(768)` queries were not executed against a live PostgreSQL container; automated tests ran on SQLite with a Python cosine-similarity fallback.
- **Live External APIs**: Live Gemini API evaluation and live Google OAuth token exchange were not executed without external credentials.
- **Scope**: Single-user only; no bank feed connections, no tax filing, and no automatic email sending.

---

## 19. Future Improvements

- Execute and benchmark `GeminiLLMProvider` and `OllamaLLMProvider` on `data/private/` and `evaluate_extraction.py` / `evaluate_ask.py`.
- Run integration tests against PostgreSQL 16 + `pgvector` in CI via `docker-compose.yml`.
- Add Alembic migration versioning on top of the SQL migrations in `backend/migrations/`.
- Support OAuth token refresh and attachment-level PDF hash deduplication for Gmail sync.

---

## 20. Engineering Highlights

- **Zero-Trust LLM Boundary**: LLMs never write SQL, never compute balances, never decide sender trust, and never send emails; all outputs pass through `extra="forbid"` Pydantic schemas or DB-value validators before persistence.
- **Exact Financial Arithmetic**: `Decimal` in Python and `NUMERIC(12, 2)` in SQL end-to-end, with currency-bucketed totals so `USD`, `EUR`, and `GBP` are never mixed.
- **Honest, Reproducible Evaluation**: Separate `dev`, `holdout`, and untuned `unseen` benchmarks (`evaluate_extraction.py`, `evaluate_ask.py`) with null-correct, hallucination, and missed-value metrics per field.
- **Defense-in-Depth**: Combines header-only domain matching, `SPF`/`DKIM`/`DMARC` parsing, delimiter-escape neutralization, Luhn-checked PII redaction, `APP_ACCESS_TOKEN` timing-safe auth, and a pre-commit secret scanner.
