# Tasks

`[x]` done and verified · `[ ]` not done · `[!]` blocked

## Stage 0: Requirements and architecture
- [x] Read PLAN.md; inspect repository and environment
- [x] Analyse three reference repositories and their licenses
- [x] Write architecture, schema, decisions, plan, and experiment protocol
- [x] Owner approval

## Stage 1: Foundation
- [x] Backend project, configuration, structured logging, error format
- [x] SQLAlchemy models and first migration for users, videos, and jobs
- [x] Worker loop with leases and retries
- [x] Health endpoints
- [x] Frontend project, routing, layout, dashboard on live health data
- [x] Docker files and Compose; `.env.example`; CI; secret scan
- [x] Tests: configuration, migrations up and down, health, job recovery

## Stage 2: Ingestion
- [x] URL parsing; metadata; upload parsing; optional automatic fetch
- [x] Segment storage, duplicates, typed failures
- [x] Library, Add Video, and transcript pages with working player seek

## Stage 3: Chunking and embeddings
- [x] Sentence builder; three chunkers; property-based timing tests
- [x] Windowed embedding; dimension and length checks
- [x] FAISS save, load, update, rebuild; model versioning

## Stage 4: Baseline RAG
- [x] LLM interface, Gemini adapter, fake provider
- [x] Answer pipeline with citation checks and insufficient-evidence outcome
- [x] Sessions and chat UI with clickable citations

## Stage 5: Advanced retrieval
- [x] BM25, RRF, reranker, four strategies, filters, logging
- [x] Follow-up rewriting
- [x] Metrics code (moved to Stage 8)

## Stage 6: Educational features
- [x] Summaries, notes, quizzes, three explanation levels
- [x] Saved notes and quiz attempts; pages for each

## Stage 7: Multi-video
- [x] Collections, balanced cross-video retrieval, comparisons, combined summaries
- [x] Tests that sources and timestamps never cross videos

## Stage 8: Evaluation
- [x] Dataset drafts, E1–E8, charts, dashboard, written findings
- [x] Owner review of the questions: all 212 marked correct (2027-01-01)

## Stage 9: Integration and deployment
- [x] End-to-end browser run, phone layout check, search timings
- [x] Accessibility audit with `scripts/a11y.mjs` (not tried with a real screen reader)
- [x] Docker verified; README, API documentation, screenshots

## Added after the plan: AI transcripts (TD-18)
- [x] YouTube links, direct file links, and uploads; full transcript with download and copy
- [x] Try the prompt on one real video (through the chat interface)
- [x] Tried in the running app: YouTube link, and a short video, sound file, and photo
- [ ] Try files over 14 MB and a link to another website (not possible in this environment)
- [x] Fix time drift: a stronger model for transcripts (one video tried)
- [x] Docker images rebuilt; upload checked through the running stack
