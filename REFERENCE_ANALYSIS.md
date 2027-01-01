# Reference analysis

Three repositories were read in full on 2026-12-25. This file records what each one does, what it gets wrong, and what we take from it as an *idea*. No code is copied from any of them.

| | A. [Jatin07gupta/VideoRAG](https://github.com/Jatin07gupta/VideoRAG) | B. [Haxry/youtubegpt](https://github.com/Haxry/youtubegpt) | C. [siddharthp-git/Vector-Search-on-youtube-videos](https://github.com/siddharthp-git/Vector-Search-on-youtube-videos) |
|---|---|---|---|
| Commit read | `1f02ab4` | `21b0f20` | `d384402` |
| Shape | One 214-line Streamlit file | FastAPI + React + PostgreSQL app | Six CLI scripts passing JSON files |
| Transcript source | LangChain `YoutubeLoader` | `youtube-transcript-api`, typed errors | `youtube-transcript-api` |
| Chunking | LangChain semantic, falls back to 1000/200 characters | Recursive, 1000/200 characters | Sentence rebuild, then semantic, then duration limits (8–35 s) |
| Timestamps on chunks | **None** | Start only | Start and end; some are estimates |
| Embeddings | Gemini API | Bedrock Titan v2 | `all-MiniLM-L6-v2` |
| Dense search | FAISS, in memory | FAISS, one persisted index per video | Brute-force cosine over JSON |
| Sparse search | BM25 | None | None |
| Fusion | LangChain ensemble, equal weights | None | None (see below) |
| Reranking | FlashRank, top 3 | None | Cross-encoder, blended 0.65/0.35 with cosine |
| Generation | Gemini, 2-line prompt | Claude, grounded prompt with history | None; returns the best moment |
| Citations | Asks the model for quotes; no times | Model writes `[MM:SS]`, parsed by regex | Deep link to the top chunk |
| Follow-ups | History is shown but never used | Question condensed using last 6 messages | None |
| Multi-video | No | No | No |
| Retrieval metrics | None | None | Three hard-coded queries, printed only |
| Tests | None | 35 backend cases, no frontend tests | None |
| License | README says "MIT"; **no LICENSE file** | **None** | **None** |

## Licensing

B and C carry no license, so default copyright applies and their code may not be reused. A states MIT in its README but does not include the license text or a copyright notice. We treat all three as read-only. General techniques (hybrid search, per-video indexes, sentence rebuilding) are not specific to these projects, and we implement them independently.

## Defects worth learning from

"Reproduced" means I ran the function or library involved. "Read" means the conclusion comes from the source alone.

| Repo | Finding | Basis | Our rule |
|---|---|---|---|
| B | **Citations are not validated.** `parse_citations("Covered at [99:59].")` returns a citation at 5999 s, whatever was retrieved. | Reproduced | The model cites source IDs only. The server looks up times. |
| B | **Inline timestamp links do not work.** `react-markdown` 9.0.1 strips the custom `seek:` URL, so the custom link handler receives an empty `href`. The separate "Jump to" chips do not use that path. | Reproduced (isolated render with the same version) | Render citations as components from structured data; test the click. |
| B | **A crash strands a video.** Work runs in FastAPI `BackgroundTasks`; after a restart, an in-progress status is treated as "leave alone", so resubmitting never restarts it. | Read | Jobs are database rows with leases and retries. |
| B | Index loading uses pickle (`allow_dangerous_deserialization=True`). | Read | FAISS binary only; metadata stays in PostgreSQL. |
| B | Reuse check ignores the embedding model and chunk settings, so changing either leaves stale indexes in use. | Read | Index identity includes model, revision, and chunk configuration. |
| C | **Cleaning corrupts technical content.** "1 1 0 0" becomes "1 0"; "0.01" is split into two sentences; "Entropy is zero." is deleted because it has under four words. | Reproduced | Store raw text unchanged. Never dedupe tokens, split decimals, or drop short sentences. |
| C | **Timestamps drift.** The refine step drops sentences, then reassigns times by character share from the chunk start, so later pieces shift earlier. | Read | Times come only from original segments. |
| C | URL parsing accepts any host and channel URLs (`example.com/watch?v=…` passes). | Reproduced | Host allowlist, exact 11-character ID. |
| C | Timestamps are embedded as text (`time: 120.5s…`), adding content unrelated to meaning. | Read | Times are metadata, not embedding input. |
| C | Its README says "Hybrid Search", but the code does vector search, filters, and reranking. There is no keyword retrieval. | Read | Name strategies for what they do. |
| A | Timestamps are lost at load, so its citations cannot link to a moment. | Read | Segment timing is carried through every stage. |
| A | Semantic splitting relies on sentence punctuation, which auto-generated captions often lack; the code has a fallback for a single-chunk result. | Read | Sentence building also uses pauses and length limits. |
| A | On any generation error it tries the next available model, so answers may come from an unknown model. | Read | One configured model; the served version is recorded. |

## Ideas we adopt

| Idea | From | How we change it |
|---|---|---|
| Hybrid, then rerank | A | Our own RRF with a configurable constant; every stage's rank and score is logged |
| One FAISS index per video | B | Exact inner-product index with database IDs; no pickle |
| Return at once, poll for status | B | Durable jobs instead of in-process tasks |
| Typed transcript errors, manual captions preferred over automatic | B | Kept as a concept behind a provider interface |
| Condense follow-ups; bounded history | B | The rewritten query is stored and shown, so bad rewrites are visible |
| Test vector round trips with a deterministic embedder | B | Same principle, plus a fake LLM |
| Rebuild sentences from punctuation *and* pauses | C | Non-destructive; keeps links to source segments |
| Minimum and maximum chunk duration | C | Optional limits, evaluated rather than assumed |
| Separate display text and embedding text | C | Embedding text may add the video title; tested as an ablation |
| Start playback slightly before the cited moment | C | Player lead-in only; the citation keeps its exact time |

## Ideas we reject

- **LangChain as the core.** Chunking, RRF, and citation handling are the parts this project must be able to explain and measure. Plain code is short and gives direct control over segment mapping.
- **Blending cross-encoder and cosine scores with fixed weights** (C). The scales differ and the weights have no evidence behind them. We rank by cross-encoder score alone.
- **Asking the user for an API key in the browser** (A). Keys stay on the server.

## The gap

None of the three measures retrieval quality, answers across videos, or verifies citations. Those are where this project should put its effort:

1. Citations that cannot point to an unretrieved source.
2. A benchmark that compares strategies, including chunking strategies, fairly.
3. Cross-video retrieval that keeps source identity intact.
