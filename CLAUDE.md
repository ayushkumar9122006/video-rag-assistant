# YouTube Intelligence

RAG assistant for educational YouTube videos. `PLAN.md` holds the requirements; `TECHNICAL_DECISIONS.md` records agreed changes to it.

## Commands
Backend, from `backend/` (needs PostgreSQL with role and database `yti`):
```bash
uv sync && uv run alembic upgrade head
uv run uvicorn app.main:app --reload    # API on :8000
uv run python -m app.worker             # job worker
uv run ruff check . && uv run mypy app && uv run pytest -n 3
```
Frontend, from `frontend/`: `npm run dev`, `npm test`, `npm run build`.
After changing the API: `backend/.venv/bin/python scripts/export_openapi.py`, then `npm run gen:api`.
Whole stack: `docker compose up --build`, then http://localhost:8080. Browser checks of a running app: `node scripts/e2e.mjs` and `node scripts/a11y.mjs`.
Experiments: see "Running" in `EXPERIMENTS.md`. Then `python3 scripts/update_results.py`.
Enable the secret scan once per clone: `git config core.hooksPath .githooks`.

## Workflow
- Complete the stages in order. The owner approved all of them on 2026-12-25; no approval is needed between stages.
- Read `TASKS.md` and the latest `DEVELOPMENT_LOG.md` entry first.
- End a stage by running the tests, updating both files, and committing.
- Ask before deploying, spending money, deleting data, or exposing private information.

## Honesty
- Never invent test results, metrics, or API responses.
- Report skipped or blocked checks as *not verified*.
- Make no quality claim without a run recorded in `EXPERIMENTS.md`.
- Do not delete or weaken tests to make them pass.
- Choose settings on the `dev` split only. Commit the code before a recorded run.

## Invariants
- Timestamps come from stored segments, never from the LLM and never estimated.
- The LLM cites source IDs; the server validates them.
- A result always carries its video. Sources never mix between videos.
- Raw transcript text is never modified.
- FAISS IDs are `chunk_vectors.id`. Do not use pickle.
- Never embed text longer than the model's limit.
- `preprocessing`, `chunking`, `retrieval`, and `rag` do not import FastAPI or SQLAlchemy.
- No proxies, cookies, or other ways around YouTube restrictions.
- Do not copy code from the repositories in `REFERENCE_ANALYSIS.md`.

## API keys and secrets
The owner's credentials are confidential.
- Never print, log, screenshot, or document a key. Never log request headers.
- Keep keys in environment variables or the platform's secret store. `.env` is ignored by Git; `.env.example` has empty values only.
- Send a key only to its own provider, and never to the frontend.
- The Git hooks scan every commit and push. Never bypass them with `--no-verify`.
- If a key is ever exposed, tell the owner at once and recommend rotating it.
