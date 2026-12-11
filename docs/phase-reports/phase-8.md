# Phase 8 Report — README, Access Guard, and Deployment Docs

## Tests & Evaluations Run
- `pytest backend/tests -v`: **52 passed in 6.20s** (including `test_auth_guard.py`).
- `scripts/evaluate_extraction.py --provider mock`: `dev` 100.0% (50), `holdout` 100.0% (20), `unseen` 16.67% (12).
- `scripts/evaluate_reconciliation.py`: `34/34 (100.0%)`, 8 review items.
- `scripts/evaluate_ask.py`: `labelled` 18/18 (100.0%), `unseen` 1/9 (11.11%).
- `tsc --noEmit` & `next build`: **PASSED**.
- `scripts/test_ui_playwright.py`: **PASSED** at `375x812` and `1280x800`.

## Key Code
- `backend/app/main.py` & `backend/app/config.py`: `APP_ACCESS_TOKEN` middleware guard (`secrets.compare_digest`) + `backend/tests/test_auth_guard.py`.
- `README.md`: architecture diagram, setup, env table, measured results, limitations, security, and deployment steps.
