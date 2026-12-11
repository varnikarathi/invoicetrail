# Phase 5 Report — Ask & Follow-Ups

## Tests & Evaluations Run
- `pytest backend/tests -v`: **41 passed in 5.38s** (including `test_sql_like_strings_in_plan_parameters_are_bound_safely`).
- `scripts/evaluate_ask.py` (`provider=mock`, pipeline verification only):
  - Labelled (18 questions, including 4 adversarial): **18/18 (100.0%)**
  - Unseen (9 differently worded questions, router not tuned): **1/9 (11.11%)**
- `scripts/test_ui_playwright.py`: **PASSED** at `375x812` and `1280x800` (`scrollWidth <= innerWidth`), keyboard submit, and error state.
- `tsc --noEmit` & `next build`: **PASSED**.

## Key Code
- `backend/migrations/002_embeddings.sql` & `backend/app/services/embeddings.py`: model-tagged vector storage + Python cosine-similarity fallback on SQLite; `scripts/reindex_embeddings.py`.
- `backend/app/schemas.py` (`AskPlan`), `backend/app/services/ask.py`, `backend/app/api/ask.py`: fixed 6-query parameterised SQL catalogue, Python relative-date resolution, unambiguous client matching, quoted email snippets with `[Unverified sender]` / `stated in email` labels, 300-char limit.
- `frontend/src/app/ask/page.tsx` & `frontend/src/components/AppNav.tsx`: plain-text Ask UI with source links.

## How to Try It
```powershell
.\.venv\Scripts\python.exe scripts\evaluate_ask.py
.\.venv\Scripts\python.exe -m pytest backend\tests -v
```

## Known Gaps
- Docker is not installed in this environment, so `002_embeddings.sql` (`pgvector` `VECTOR(768)`) was not applied to a live Postgres container; tests run against SQLite with Python cosine similarity.
- Mock embeddings are hash-based and verify plumbing only; live Gemini Ask/embedding evaluation is pending an API key.
