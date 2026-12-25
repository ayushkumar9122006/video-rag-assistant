# Experiments

**No experiments have been run. There are no results yet.** This is the protocol, fixed in advance so that results cannot shape the method.

## Dataset

- Target: 20–30 lectures and about 200 questions: factual, conceptual, mathematical, comparative, multi-hop, and unanswerable.
- Labels are time spans in a video (TD-12). Each question also has an expected answer and an answerability label.
- Questions may be drafted with an LLM, but only those a person has reviewed count in reported results.
- The split is by video. Multi-video questions use videos from one split only. Settings are tuned on `dev`; `test` is run once per final configuration.

## Metrics

| Metric | Definition here |
|---|---|
| Relevant chunk | Overlaps a labelled span by at least half of the shorter of the two |
| Precision@K, Recall@K, MRR, NDCG@K | Standard, over relevant chunks |
| Span recall@K | Share of labelled spans covered by the top K. **Main metric for comparing chunkers**, since chunk counts differ |
| Context tokens | Reported beside span recall, because larger chunks cover more by default |
| Timestamp accuracy | Share of citations whose start falls inside a labelled span, within a stated tolerance |
| Refusal quality | Precision and recall on unanswerable questions |
| Faithfulness, relevance, evidence support | Ragas and custom checks, with a hand-checked sample |
| Cost | p50 and p95 latency, tokens, estimated price with the date of the price used |

Unanswerable questions are excluded from retrieval metrics. Comparisons are paired by question with bootstrap 95% confidence intervals, resampled by video. If an interval includes zero, the result is reported as inconclusive.

## Experiments

| # | Question | Variants | Fixed |
|---|---|---|---|
| E1 | Which chunker? | fixed, sentence, semantic | MiniLM, `vector` |
| E2 | How much does truncation cost? | 400 windowed, 400 truncated, 220 | fixed chunks |
| E3 | Which embedding model? | MiniLM and at least one model with longer input | best chunker |
| E4 | Which retrieval strategy? | `vector`, `bm25`, `hybrid`, `hybrid_reranked` | best chunker and model |
| E5 | How do top-K and candidate count matter? | several values | best strategy |
| E6 | How much context? | several token budgets | best strategy |
| E7 | Does validation help? | basic prompt, grounded prompt, grounded with checks | best retrieval |

Changing one factor at a time can miss interactions. This is a known limit, accepted for cost.

## Records

Each run saves its dataset version, Git commit, full configuration, model revisions, seed, hardware, and per-question results as JSON and CSV in `experiments/`. Charts are generated from those files.

## Results

None yet.
