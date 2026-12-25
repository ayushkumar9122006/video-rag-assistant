# YouTube Intelligence

An assistant for learning from long educational videos. Ask a question and get an answer based on the video's transcript, with links to the exact moments that support it.

**Status: design stage. There is no runnable application yet.**

## Design in brief

- Hybrid retrieval: FAISS and BM25, combined with Reciprocal Rank Fusion and reranked by a cross-encoder.
- Citations checked by the server. The language model cannot supply timestamps.
- A clear "not enough evidence" answer when the video does not cover a question.
- A benchmark that compares each retrieval component.

## Documents

| File | Contents |
|---|---|
| [PLAN.md](PLAN.md) | Requirements |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Components, pipelines, API |
| [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md) | Tables and constraints |
| [TECHNICAL_DECISIONS.md](TECHNICAL_DECISIONS.md) | Choices and alternatives |
| [REFERENCE_ANALYSIS.md](REFERENCE_ANALYSIS.md) | Study of three similar projects |
| [DEVELOPMENT_PLAN.md](DEVELOPMENT_PLAN.md) | Stages and risks |
| [EXPERIMENTS.md](EXPERIMENTS.md) | Evaluation protocol |
| [TASKS.md](TASKS.md), [DEVELOPMENT_LOG.md](DEVELOPMENT_LOG.md) | Progress |
