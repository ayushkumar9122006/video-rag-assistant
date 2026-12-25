# Development plan

[PLAN.md](PLAN.md) holds the requirements and acceptance criteria. This file adds delivery order, dependencies, and risks. Progress is tracked in [TASKS.md](TASKS.md).

## Stages

| Stage | Outcome | Needs |
|---|---|---|
| 0 | Design and reference analysis | – |
| 1 | App skeleton with database, worker, and health checks | – |
| 2 | URL or upload becomes stored, timed segments | Live fetch check: YouTube access |
| 3 | Chunks, embeddings, saved indexes | Real models: Hugging Face access |
| 4 | Single-video answers with verified citations | Live answers: Gemini key |
| 5 | BM25, hybrid, reranking, first small benchmark | Hugging Face access |
| 6 | Summaries, notes, quizzes, explanations | Gemini key |
| 7 | Collections and cross-video answers | Gemini key |
| 8 | Full benchmark and experiments | **Human review of questions** |
| 9 | Complete UI, Docker check, documentation | Working Docker image builds |

The UI grows with each stage instead of waiting for Stage 9, so every feature is checked end to end when it is built. A small reviewed question set starts in Stage 5, because retrieval choices need it.

A stage ends when its criteria pass, results are logged in [DEVELOPMENT_LOG.md](DEVELOPMENT_LOG.md), and a commit is made. Checks blocked by missing access are listed as *not verified*, never as passed.

## Risks

| Risk | Impact | Response |
|---|---|---|
| Automatic transcript fetch conflicts with YouTube's terms or is blocked | High | Off by default; upload always works (TD-03) |
| The development environment cannot reach YouTube or Hugging Face | High | Allow the hosts, or verify those parts on the owner's machine |
| No Gemini key | High from Stage 4 | Fake provider for tests; live checks marked as not verified |
| Benchmark review takes human time: about 200 questions | High | Drafts are prepared for review; unreviewed questions are excluded from reported results |
| Benchmark transcripts are copyrighted | Medium | Prefer Creative Commons lectures; commit questions, IDs, and time spans, not transcripts |
| Auto-captions lack punctuation and garble terms | Medium | Pause-aware sentences; report results by caption type |
| Citations are real but do not support the claim | Medium | Quote matching, plus measured faithfulness |
| Hybrid or reranking may not help | Medium | Report it either way; choose the default from data |
| LLM cost grows with experiments | Medium | Cache by configuration; estimate and ask before large paid runs |
