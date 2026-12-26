# Experiments

This protocol was written before any experiment. Changes made since then are listed under [Changes to the protocol](#changes-to-the-protocol).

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
| Timestamp accuracy | Share of citations whose start falls inside a labelled span, give or take 15 seconds |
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
| E8 | Same as E4 inside the question's own lecture | the four strategies | defaults |

Changing one factor at a time can miss interactions. This is a known limit, accepted for cost.

## Changes to the protocol

Made after looking at `dev` and before any run on `test`:

- **Scope.** Most lectures have 6 to 16 chunks, so the top 6 inside one lecture is nearly everything. E1–E6 therefore search all lectures of a split at once. E8 was added to measure search inside the question's own lecture.
- **Selection rule.** A default changes only if `dev` gives a conclusive reason, and a slower step must earn its cost. On `dev`, reranking took 20 to 50 times longer, did not improve any ranking metric conclusively, and ranked conclusively worse inside one lecture. The default strategy changed from `hybrid_reranked` to `hybrid`.
- **Thresholds.** The lowest best-cosine of an answerable `dev` question was 0.42 and the lowest best rerank score was −7.45. `min_cosine` is set to 0.3 and `min_rerank_score` to −9, which keeps all of them and stops 2 of 8 unanswerable ones before the language model is called.
- **E5** varies top-K and the candidate count without reranking, following the new default.
- **E7** uses all unanswerable questions and an even sample of 30 answerable ones, because the provider's free tier limits requests.

## Records

Each run saves its dataset version, Git commit, full configuration, model revisions, seed, hardware, and per-question results as JSON and CSV in `experiments/`. Charts are generated from those files.

## Results

None yet.
