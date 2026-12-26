# Architecture

This describes the system as built. [TASKS.md](TASKS.md) lists the work, and [TECHNICAL_DECISIONS.md](TECHNICAL_DECISIONS.md) the reasons.

## System

```mermaid
flowchart LR
  UI["React app"] -->|"/api/v1"| API["FastAPI"]
  API --> PG[("PostgreSQL")]
  W["Worker process"] --> PG
  W --> IDX[["FAISS files"]]
  API --> IDX
  API --> LLM["LLM provider (Gemini)"]
  W --> LLM
  W --> YT["Transcript and metadata providers"]
  UI -.->|"IFrame player"| YTP["YouTube"]
```

There is one Python codebase and image, run as two processes: `api` and `worker`. The worker claims jobs from a PostgreSQL table. There is no Redis and there are no microservices.

PostgreSQL is the source of truth. FAISS files are derived data and can always be rebuilt from it.

## Backend modules

| Module | Responsibility | May depend on |
|---|---|---|
| `api/` | HTTP routes, request and response schemas, error mapping | services |
| `services/` | Use cases and transactions | everything below |
| `ingestion/` | URL parsing, metadata and transcript providers | – |
| `preprocessing/` | Normalising, sentence building | – |
| `chunking/` | Fixed, sentence, and semantic chunkers | preprocessing, embeddings interface |
| `embeddings/` | Embedder interface, Sentence Transformers | – |
| `retrieval/` | FAISS, BM25, RRF, reranker, strategies | embeddings interface |
| `rag/` | Query rewriting, context selection, prompts, citation checks | retrieval, llm |
| `llm/` | Provider interface, Gemini adapter | – |
| `education/` | Summaries, notes, quizzes, explanations | rag, llm |
| `jobs/` | Queue, leases, retries, worker loop | services |
| `database/` | Models, sessions, repositories, migrations | – |
| `evaluation/` | Dataset, metrics, experiment runner | retrieval, rag |

The algorithm modules (`preprocessing`, `chunking`, `retrieval`, `rag`) do not import FastAPI or SQLAlchemy, so experiments run the same code as the app.

## Ingestion

```mermaid
flowchart TD
  A["POST /videos"] --> B{"Valid YouTube URL?"}
  B -->|no| E1["422"]
  B -->|yes| C{"Already ingested?"}
  C -->|yes| R["Return the existing video"]
  C -->|no| J["Create video and job, return 202"]
  J --> T["Get transcript"]
  T -->|unavailable| N["needs_transcript: offer upload"]
  T --> S["Store raw segments"]
  S --> K["Chunk"] --> M["Embed"] --> F["Write index, mark ready"]
```

- **Providers.** Transcripts come from an uploaded SRT, VTT, or JSON file, or from an automatic fetch that is **off by default** ([TD-03](TECHNICAL_DECISIONS.md#td-03-transcript-sources)).
- **Timing.** Every chunk stores its first and last segment. `start_time` and `end_time` come from those segments and are never estimated.
- **Durability.** Each step is idempotent. If a worker dies, its lease expires and another attempt runs.
- **Index writes.** The worker writes to a temporary file, renames it, then marks the index ready in the database. Readers only open ready indexes.

## Retrieval

| Strategy | Steps |
|---|---|
| `vector` | Dense search |
| `bm25` | Keyword search |
| `hybrid` (default) | Dense + BM25 → RRF |
| `hybrid_reranked` | Dense + BM25 → RRF → cross-encoder |

All strategies implement one interface and return the same result type, with the chunk, its video, and each stage's rank, score, and latency.

`RRF(d) = Σⱼ 1 / (k₀ + rankⱼ(d))`. Ranks start at 1, `k₀` defaults to 60, and a chunk missing from a list adds nothing for that list. Ties break on chunk ID so results are repeatable.

- **Dense.** Each video has its own exact inner-product index over normalised vectors. A multi-video query searches only the selected videos and merges by score. Because search is exact, this equals searching one combined index with a filter.
- **Long chunks.** MiniLM reads only the first 256 word pieces. A 400-token chunk is therefore embedded as overlapping windows, and its score is its best window ([TD-05](TECHNICAL_DECISIONS.md#td-05-400-token-chunks-and-a-256-token-model)).
- **BM25.** Term statistics cover the selected videos together, so scores are comparable between them.

## Answering

```mermaid
flowchart TD
  Q["Question"] --> RW{"Follow-up?"}
  RW -->|yes| RQ["Rewrite as standalone"]
  RW -->|no| RT["Retrieve"]
  RQ --> RT
  RT --> G{"Evidence strong enough?"}
  G -->|no| X["Insufficient evidence"]
  G -->|yes| CS["Select context, label S1…Sn"]
  CS --> L["LLM: structured output"]
  L --> V{"Citations valid?"}
  V -->|no, first time| L
  V -->|no, second time| X
  V -->|yes| A["Answer with timestamps"]
```

The model never sees or writes a timestamp as a citation. It returns:

```json
{
  "answerable": true,
  "claims": [
    {"text": "…", "evidence": [{"source_id": "S2", "quote": "…"}]}
  ]
}
```

The server then checks that:

1. every `source_id` was in the prompt;
2. every claim has evidence;
3. each quote matches that source's text, allowing for small differences.

The matched quote also locates the exact transcript segment, so a citation can point to the sentence rather than the start of a chunk. These checks prove a citation is real. They do **not** prove the claim follows from it; faithfulness is measured separately in [EXPERIMENTS.md](EXPERIMENTS.md).

For comparisons across videos, retrieval reserves a minimum number of context slots per selected video, so one long lecture cannot crowd out the others. If a video has no relevant evidence, the answer says so.

## Educational features

Summaries, notes, video comparisons, and quizzes run as background jobs over whole transcripts, not over search results, so nothing important is missed. The transcript is split into labelled sources of about 700 characters. Material too long for one request is condensed part by part and then combined.

Each kind has a Pydantic output schema with source IDs, which the server checks and turns into times. In a comparison, a statement about one video may cite only that video. Invalid output gets one repair attempt and then a clear error. The API withholds quiz answers until the attempt is submitted. Explanations at three levels are part of chat.

## API

All paths are under `/api/v1`. Errors share one shape: `{"error": {"code", "message", "details"}}`.

| Method and path | Purpose |
|---|---|
| `GET /health/live`, `GET /health/ready` | Process up; database, index directory, and worker status |
| `POST /videos`, `GET /videos`, `GET /videos/{id}`, `DELETE /videos/{id}` | Library |
| `PUT /videos/{id}/transcript`, `GET /videos/{id}/transcript` | Upload; read segments |
| `POST /videos/{id}/reindex`, `GET /videos/{id}/job` | Rebuild with new settings; progress |
| `POST /search` | Retrieval only; works without an LLM key |
| `POST /sessions`, `GET /sessions`, `DELETE /sessions/{id}` | Conversations about one or more videos |
| `GET /sessions/{id}/messages`, `POST /sessions/{id}/messages` | Read; ask a question |
| `POST /materials`, `GET /materials`, `GET /materials/{id}`, `DELETE /materials/{id}` | Summaries, generated notes, comparisons, quizzes |
| `POST /materials/{id}/retry` | Run a failed one again |
| `POST /materials/{id}/attempts`, `GET /materials/{id}/attempts` | Submit a quiz; past scores |
| `/collections`, `/collections/{id}` | Collections of videos |
| `/notes`, `/notes/{id}` | The student's own notes |
| `GET /evaluation/experiments` | Recorded results |
| `GET /settings`, `PATCH /settings` | Preferences; reports whether a key is set, never its value |

The full contract is in [docs/openapi.json](docs/openapi.json), and at `/api/v1/docs` while the API runs.

## Frontend

React, TypeScript, Vite, Tailwind, and React Router, with TanStack Query for server state and polling. API types are generated from the OpenAPI schema so the two sides cannot drift.

The player exposes one `seekTo(videoId, seconds)` function used by the transcript, chat, notes, and quiz panels. In a multi-video workspace, a citation switches video before seeking.

## Security

- API keys are server-side environment variables. The UI cannot set or read them.
- Only the extracted video ID is used in outgoing requests, and only to fixed hosts.
- Transcripts are untrusted text. They are delimited in prompts, the model has no tools, and citations are checked in code.
- Uploads have size, type, and segment-count limits. Model Markdown is rendered without raw HTML.
- **There is no login.** The app runs as one local user and binds to localhost. Authentication is required before any public deployment.

## Testing

| Level | Covers |
|---|---|
| Unit | URL parsing, chunk boundaries, timing, RRF, metrics, citation checks |
| Property-based | No segment lost, times ordered, chunk text matches its segments |
| Integration | Real PostgreSQL and FAISS with deterministic embedder and fake LLM |
| Model tests (opt-in) | Real MiniLM and cross-encoder |
| Live tests (opt-in) | Gemini and YouTube; never in the default run |
| Frontend | Vitest components; `scripts/e2e.mjs` drives the main journey in a real browser against the live app |

A skipped opt-in test is reported as skipped, not passed.
