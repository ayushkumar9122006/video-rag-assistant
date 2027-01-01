# Technical decisions

Each entry gives the decision, the reason, and the alternatives. The owner approved them on 2026-12-25.

## TD-01: Two processes and a PostgreSQL job queue
Ingestion is slow and CPU-heavy, and it must survive a restart. A worker process claims rows from a `jobs` table with leases.
**Rejected:** FastAPI `BackgroundTasks` (lost on restart; see repo B in the reference analysis); Celery with Redis (extra infrastructure without a current need).

## TD-02: Synchronous SQLAlchemy and routes
Embedding, FAISS, and reranking are blocking work. Synchronous routes run in FastAPI's thread pool and avoid blocking the event loop by accident.
**Rejected:** fully async, which adds complexity with little benefit at this scale.

## TD-03: Transcript sources
- The official API's [`captions.download`](https://developers.google.com/youtube/v3/docs/captions/download) requires OAuth from someone with permission to edit the video. It cannot fetch captions for other people's lectures.
- `youtube-transcript-api` can, but through automated, unofficial access. [YouTube's terms](https://www.youtube.com/static?template=terms) restrict automated access and downloading, and its [developer policies](https://developers.google.com/youtube/terms/developer-policies) prohibit scraping. The library's own documentation also says YouTube blocks most cloud provider IPs.

**Decision:** a provider interface with two implementations. Transcript upload (SRT, VTT, JSON) is always available. Automatic fetching is built but off by default behind `TRANSCRIPT_AUTOFETCH_ENABLED`, with the terms issue documented. We will not add rotating proxies, cookies, or other ways around blocks.
**Later:** official captions through OAuth for videos the user owns; speech-to-text for audio the user supplies.

## TD-04: Metadata from oEmbed
It needs no key and gives the title, channel, and thumbnail. It does not give duration, so duration comes from the player or the last transcript segment. If the lookup fails, ingestion continues and the title can be edited.

## TD-05: 400-token chunks and a 256-token model
The plan specifies 400-token chunks and `all-MiniLM-L6-v2`. The [model card](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) says input beyond 256 word pieces is truncated by default. Used as written, roughly the last third of every full chunk would be invisible to dense search, with no error.

**Decision:** keep 400/80 for chunks, but embed each chunk as overlapping windows that fit the model and score it by its best window. The code refuses to embed text longer than the model's limit.
**Alternatives, both tested in EXPERIMENTS.md:** chunks of about 220 tokens; plain truncation, to measure the damage.

## TD-06: One exact FAISS index per video
`IndexIDMap2(IndexFlatIP)` over normalised vectors. Rebuilding or deleting one video touches one file, and video filters cannot leak. A one-hour lecture is on the order of tens of chunks, so approximate search has nothing to speed up.
**Rejected:** one global index (deletes and filters are harder); IVF or HNSW (approximation would add noise to experiments); pgvector (a sound choice that would remove the separate files, but the project specifies FAISS).

## TD-07: Our own BM25 tokeniser, RRF, and pipeline
`rank-bm25` does the scoring. We own the tokeniser because it must keep terms such as `0.01`, `x^2`, and `C++`. RRF and orchestration are plain Python.
**Rejected:** LangChain or LlamaIndex; they hide the parts this project needs to control and explain.

## TD-08: Cross-encoder reranking
`cross-encoder/ms-marco-MiniLM-L-6-v2` by default, ranking by its score alone. Query plus chunk must fit its input limit; this will be checked in code. It is trained on web search, so its benefit on lecture speech is a question for the benchmark, not an assumption.

**Update, 2026-12-26:** on the development split it added 0.2 to 0.5 seconds per question without a measured gain. The default is now `hybrid`; reranking remains a setting. See [EXPERIMENTS.md](EXPERIMENTS.md).

## TD-09: The model cites source IDs, not times
See [Answering](ARCHITECTURE.md#answering). The server supplies all timestamps from stored segments. This makes invented timestamps impossible by construction.

## TD-10: Deciding when evidence is insufficient
RRF scores depend only on rank, so they cannot show that nothing relevant was found. We use three signals: a score threshold on the cross-encoder or cosine, the model's own `answerable` flag, and citation checks. Thresholds are set per strategy on the development split only.

## TD-11: Gemini through the OpenAI-compatible API
The adapter speaks the [OpenAI-compatible protocol](https://ai.google.dev/gemini-api/docs/openai) that Gemini offers, using plain HTTP. Changing provider means changing a URL and a model name, with no new SDK. A small `LLM` interface sits above it.

The default is `gemini-3.5-flash-lite`. On 2026-12-25 it answered a structured request in about 1 second, while `gemini-3.8-flash` timed out twice at 50–55 seconds from the development environment. Each call records the model name returned by the API, because Google [reroutes](https://ai.google.dev/gemini-api/docs/pricing) some retired names.

Free-tier prompts may be used to improve Google's products. Without a key, ingestion and search work, and generation returns a clear `llm_not_configured` error. There is no fake fallback.

## TD-12: Evaluation labels are time spans
See [Evaluation](DATABASE_SCHEMA.md#evaluation). This is a deliberate change from the plan, which labels chunk IDs.

## TD-13: Ragas is not used
Ragas pulls in LangChain and other large packages, and it makes several model calls per answer, which the provider's free tier does not allow for a useful sample. Our judge uses the same definitions in one call: faithfulness is the share of claims supported by the context, and answer relevance is the similarity between the question and questions generated from the answer. As with Ragas, the scores come from a language model and need human checking.

## TD-14: Single local user
`users` exists and rows have owners, but there is no login. This keeps scope on retrieval. Authentication blocks public deployment.

## TD-15: Tooling
Python 3.13, `uv` with a lockfile, Ruff, mypy, Pytest. Node 22, npm lockfile. Docker uses CPU-only PyTorch, because the default Linux build brings large GPU libraries. Exact versions are pinned when Stage 1 installs and tests them.

## TD-16: Benchmark and results are files
The benchmark and every result are JSON and CSV files in Git, and the dashboard reads them through the API. A result therefore always sits beside the code version that produced it, can be reviewed in a diff, and needs no import step. The first design had five database tables for this.

Transcripts are not in the repository, because their source has no licence that allows it. The benchmark stores a checksum of each caption file, and the runner stops if a file differs.

## TD-17: One table for generated study material
Summaries, notes, comparisons, and quizzes are created by the same job, polled the same way, and deleted the same way. They are rows of `study_materials` whose `content` is validated by a Pydantic schema for each kind. Separate tables for quiz questions and answers would add joins without adding a query the app needs.

## TD-18: Transcripts written by Gemini
The owner asked for a full transcript from any video link, video file, or photo, including written text. Gemini can read public YouTube videos from their link, and uploaded audio, video, and images.

**Decision:** Gemini writes these transcripts (`source = "ai"`). The owner chose this on 2027-01-01 over a local speech model, which could not read YouTube links or on-screen text.

**This changes a rule.** Timestamps come from stored segments, but for AI transcripts those stored times are estimates made by a language model. The app labels them approximate. Answers still cite stored segments only, and the model that answers never produces a time.

- Each line of Gemini's answer is parsed; other lines are ignored. A cut-off answer is continued from its last moment, and a video that cannot be finished fails instead of being stored in part.
- Other sites: direct file links only. Private network addresses are refused, and there is no scraping or signing in.
- Files over 14 MB are uploaded to Google and deleted after use. Smaller ones go inside the request.
- YouTube links and small files go through the OpenAI-compatible chat interface, because that is what has been tried for real. Passing a YouTube link there is undocumented, so an answer that used too few tokens to have seen the video is refused. Busy replies are retried.

**First real trial (2027-01-01).** One Hindi video of about 50 minutes, sent through Gemini's chat interface with the app's prompt and parser (not the app's own requests). The first answer had garbled times, which led to the `[MM:SS]` form and a check that fails unreadable answers. The second covered the whole video, but its times drifted by almost 20 minutes against the chapter list, and the last quarter was not translated. Clips could not be tried: the chat interface ignores them.

**Fix (owner asked).** Transcripts use `gemini-3.5-flash`, set apart from the answering model. On the same video its times matched the chapters ([trial](EXPERIMENTS.md#ai-transcript-trial)). It costs more and is slower (about 4 to 5 minutes for this video).

## Changes from PLAN.md

| Plan | Change | Why |
|---|---|---|
| Relevant chunk IDs as ground truth | Time spans | TD-12 |
| 400-token chunks with MiniLM | Kept, with windowed embedding | TD-05 |
| Root `requirements.txt` and `Dockerfile` | `backend/pyproject.toml` with lockfile; one Dockerfile per app | Reproducible, separate builds |
| New `youtube-intelligence/` folder | This repository's root | It already exists |
| Reranked hybrid retrieval as the final pipeline | Built, but `hybrid` is the default | TD-08 |
| Evaluation tables | Files | TD-16 |
| Ragas | Own judge with the same definitions | TD-13 |
| Tables for each kind of study material | `study_materials` | TD-17 |
| – | `jobs`, `llm`, `services` modules | TD-01, TD-11, thin routes |
