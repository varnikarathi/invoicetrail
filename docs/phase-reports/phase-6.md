# Phase 6 Report — Reminder Drafts & Scheduled Sync

## Tests & Evaluations Run
- `pytest backend/tests -v`: **45 passed in 7.52s** (including `test_reminders_sync.py`: DB-only figures, hallucinated amount rejection & template fallback, edit preservation, approval without sending, paid/review ineligibility, idempotent sync logging counts only, `SYNC_ENABLED=false` by default).
- `tsc --noEmit` & `next build`: **PASSED**.
- `scripts/test_ui_playwright.py`: **PASSED** at `375x812` and `1280x800` (`scrollWidth <= innerWidth`), including generating a reminder draft on `INV-2026-007`.

## Key Code
- `backend/migrations/003_reminders_sync.sql` & `backend/app/models.py`: `ReminderDraft` (unique per invoice, `draft | edited | approved`) and `SyncRun`.
- `backend/app/services/reminders.py`: eligibility checks (blocks `paid`, `review`, not overdue, unknown/untrusted client email), strict amount validation (`validate_draft_body`), plain template fallback, edit/approve persistence (no send capability).
- `backend/app/jobs/sync.py` & `backend/app/main.py`: `python -m app.jobs.sync` CLI, `POST /api/sync`, and optional APScheduler runner (`SYNC_ENABLED=false` default).
- `frontend/src/app/invoices/[id]/page.tsx` & `frontend/src/app/page.tsx`: Reminder draft editor (`Save edits`, `Regenerate` with confirmation, `Copy`, `mailto:`, `Approve draft`) and `last_sync` + `Sync now` on Overview.

## How to Try It
```powershell
$env:PYTHONPATH="backend"; .\.venv\Scripts\python.exe -m app.jobs.sync
```

## Known Gaps
- `003_reminders_sync.sql` was tested against SQLite; live PostgreSQL DDL execution is unverified without Docker.
