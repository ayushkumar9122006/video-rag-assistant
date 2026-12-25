# YouTube Intelligence

RAG assistant for educational YouTube videos. `PLAN.md` holds the requirements; `TECHNICAL_DECISIONS.md` records agreed changes to it.

**Status: Stage 0. No application code exists yet.** Add run and test commands here when Stage 1 creates them.

## Workflow
- Work on one approved stage at a time. Stop for approval before the next.
- Read `TASKS.md` and the latest `DEVELOPMENT_LOG.md` entry first.
- End a stage by running the tests, updating both files, and committing.
- Ask before deploying, spending money, deleting data, or exposing private information.

## Honesty
- Never invent test results, metrics, or API responses.
- Report skipped or blocked checks as *not verified*.
- Make no quality claim without a run recorded in `EXPERIMENTS.md`.
- Do not delete or weaken tests to make them pass.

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
- Secrets live in `.env` on the server. Never commit them or send them to the frontend.
