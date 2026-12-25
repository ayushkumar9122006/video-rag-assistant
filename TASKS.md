# Tasks

`[x]` done and verified · `[ ]` not done · `[!]` blocked

## Stage 0: Requirements and architecture
- [x] Read PLAN.md; inspect repository and environment
- [x] Analyse three reference repositories and their licenses
- [x] Write architecture, schema, decisions, plan, and experiment protocol
- [ ] **Owner approval, including the open questions below**

## Stage 1: Foundation
- [ ] Backend project, configuration, structured logging, error format
- [ ] SQLAlchemy models and first migration for users, videos, and jobs
- [ ] Worker loop with leases and retries
- [ ] Health endpoints
- [ ] Frontend project, routing, layout, dashboard on live health data
- [ ] Docker files and Compose; `.env.example`; CI
- [ ] Tests: configuration, migrations up and down, health, job recovery

## Stage 2: Ingestion
- [ ] URL parsing; metadata; upload parsing; optional automatic fetch
- [ ] Segment storage, duplicates, typed failures
- [ ] Library, Add Video, and transcript pages with working player seek

## Stage 3: Chunking and embeddings
- [ ] Sentence builder; three chunkers; property-based timing tests
- [ ] Windowed embedding; dimension and length checks
- [ ] FAISS save, load, update, rebuild; model versioning

## Stage 4: Baseline RAG
- [ ] LLM interface, Gemini adapter, fake provider
- [ ] Answer pipeline with citation checks and insufficient-evidence outcome
- [ ] Sessions and chat UI with clickable citations

## Stage 5: Advanced retrieval
- [ ] BM25, RRF, reranker, four strategies, filters, logging
- [ ] Follow-up rewriting
- [ ] Metrics code and a small reviewed set

## Stage 6: Educational features
- [ ] Summaries, notes, quizzes, three explanation levels
- [ ] Saved notes and quiz attempts; pages for each

## Stage 7: Multi-video
- [ ] Collections, balanced cross-video retrieval, comparisons, combined summaries
- [ ] Tests that sources and timestamps never cross videos

## Stage 8: Evaluation
- [ ] Dataset drafts, **owner review**, E1–E7, charts, dashboard, written findings

## Stage 9: Integration and deployment
- [ ] End-to-end tests, accessibility and responsive checks, performance
- [ ] Docker verified; README, API documentation, screenshots

## Open questions for the owner
1. Automatic transcript fetching: off by default, as proposed in TD-03?
2. Who will review the benchmark questions, and when?
3. When will a Gemini API key be available? It is needed from Stage 4.
