# Experiments

This protocol was written before any experiment. Changes made since then are listed under [Changes to the protocol](#changes-to-the-protocol).

## Dataset

- Target: 20–30 lectures and about 200 questions: factual, conceptual, mathematical, comparative, multi-hop, and unanswerable.
- Labels are time spans in a video (TD-12). Each question also has an expected answer and an answerability label.
- Questions may be drafted with an LLM, but only those a person has reviewed count as final. The project owner reviewed all 212 questions of version 1.0 on 2027-01-01 and marked every one correct. The review page is written by `python3 scripts/review_sheet.py review.html`, and `--apply` records the file it downloads. One reviewer checked them; there was no second, independent check.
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
| Faithfulness, relevance, evidence support | A language model judge using the Ragas definitions (TD-13), and a check in code that quotes exist |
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

## AI transcript trial

2027-01-01. One Hindi video (`youtu.be/Op6PbJZ5b2Q`, last chapter at 42:04), with the transcription prompt of commit `00424de`, sent through Gemini's chat interface with a temporary script that is not in the repository. Each time is the transcript's line where a topic starts, compared with the video's own chapter list. One video and one run per row: an observation, not a benchmark. Word accuracy was not measured.

| Chapter | Listed | `gemini-3.5-flash-lite`, English | `gemini-3.5-flash`, original | `gemini-3.5-flash`, English |
|---|---|---|---|---|
| Recap | 1:10 | 1:11 | 1:09 | 1:10 |
| Output parsers | 4:04 | not recorded | 4:00 | 4:00 |
| String parser | 6:28 | 6:48 | 6:28 | 6:28 |
| JSON parser | 21:40 | 26:31 | 21:35 | 21:35 |
| Structured parser | 32:50 | 51:40 | 32:50 | 32:50 |
| Pydantic parser | 42:04 | not recorded | 42:04 | 42:04 |
| Last line | not listed | 100:29 | 53:02 | 53:02 |

The lite model also left about the last quarter in Hindi-English.

Later the same day the app itself (worker and `gemini-3.5-flash`) transcribed the video in English in 235 s: 425 lines, the last at 53:04. A test video of 17 s with known narration, and its sound and slide alone, came back with the narration and slide text correct.

## Running

```bash
git clone --depth 1 https://github.com/3b1b/captions ../captions   # from the repository root
cd backend
uv run python -m app.evaluation.experiments E1 E2 E3 E4 E5 E6 E8 --split test --captions ../../captions
uv run python -m app.evaluation.answers --split test --captions ../../captions   # E7, uses the LLM
python3 ../scripts/update_results.py
```

Results on `dev` are in `experiments/dev/`.

## The benchmark

`data/evaluation/benchmark.json`, version 1.0: 212 questions on 20 lectures by 3Blue1Brown (12 on linear algebra, 4 on calculus, 3 on neural networks, and 1 on cryptography).

| | Factual | Conceptual | Mathematical | Comparative | Multi-hop | Unanswerable | Total |
|---|---|---|---|---|---|---|---|
| `dev`, 6 videos | 11 | 23 | 7 | 3 | 3 | 8 | 55 |
| `test`, 14 videos | 39 | 64 | 15 | 9 | 12 | 18 | 157 |

An AI model read every transcript and wrote the questions, the expected answers, and a short phrase that marks where the answer is. A script turned each phrase into the time span of its sentence. This has known biases:

- The author had just read the lecture, so questions share more words with it than a student's would. This favours BM25, and hybrid search with it.
- Only the main moments are labelled. A correct passage elsewhere counts as wrong, so the scores are lower bounds.
- One speaker, well-edited captions, and mathematics only. Automatic captions and other subjects may behave differently.

## Results on `test`

- **Hybrid search is best (E4).** It found 96% of the labelled moments, against 88% for vector search and 92% for BM25. The gain over vector search is conclusive.
- **Reranking did not earn its cost.** It took 40 to 70 times longer than hybrid search in two runs on the same machine. Across all lectures it scored lower than hybrid, and inside one lecture its MRR was higher (0.840 against 0.808); neither difference is conclusive. On `dev` it was conclusively worse than vector search inside one lecture, and that did not repeat on `test`.
- **Silent truncation does damage (E2).** Cutting chunks at the model's limit lost 6 points. Chunks of 220 tokens lost 9, while giving the language model about half as much text.
- **The model with the longer input was not better (E3).** BGE small found conclusively fewer moments than windowed MiniLM.
- **No chunking strategy won (E1).** Semantic chunks matched the others with a third less text, which may be worth a closer look.
- **More context finds more, slowly (E5, E6).** Going from 2,400 to 4,000 tokens adds 2 points for 70% more text.
- **Multi-hop questions are the weak point.** Hybrid search found only 65% of the moments that the 12 multi-hop questions need.
- **Answers were reliable under every prompt, so E7 cannot rank them.** On 48 questions, all 18 unanswerable ones were declined by all three variants, and the judge found no unsupported claim. The app's configuration answered 28 of 30 answerable questions and declined 2. The basic prompt answered 29, one of them only partly right, and gave one quote that is not in the source; the checks exist for that case. The questions were too easy to separate the variants. The rerun after the review reused the saved model replies, because the questions did not change, so it is not a second sample of the model.
- **The basic prompt is not a system without safeguards.** All variants must return an `answerable` flag and quotes, which already invites the model to decline. A free-text chatbot was not tested.

**Checking the judge.** A faithfulness of 1.000 could mean a judge that approves everything. Two unsupported claims were added to each of 9 answers: one invented, and one taken from another question's answer. The judge rejected all 18 and accepted every original claim. The AI model that built this project also read 7 answers beside their quotes and found no error. Neither replaces review of the answers by a person.

<!-- results:start -->
### E1: Chunking strategy

Which way of splitting transcripts finds the labelled moments best? 139 questions, commit `6c11fe4`.

| Variant | Moments found | MRR | NDCG | Precision | Recall | Context tokens |
|---|---|---|---|---|---|---|
| fixed | 0.879 | 0.695 | 0.693 | 0.213 | 0.847 | 2302 |
| sentence | 0.861 | 0.712 | 0.706 | 0.198 | 0.834 | 2212 |
| semantic | 0.860 | 0.684 | 0.707 | 0.175 | 0.854 | 1531 |

- sentence − fixed, moments found: **-0.018**, 95% interval -0.068 to +0.029 (inconclusive)
- semantic − fixed, moments found: **-0.019**, 95% interval -0.079 to +0.027 (inconclusive)

### E2: Embedding long chunks

What is lost if text beyond the model's 254-token limit is silently cut off? 139 questions, commit `2d0a515`.

| Variant | Moments found | MRR | NDCG | Precision | Recall | Context tokens |
|---|---|---|---|---|---|---|
| 400 tokens, windowed | 0.879 | 0.695 | 0.693 | 0.213 | 0.847 | 2302 |
| 400 tokens, truncated | 0.820 | 0.644 | 0.613 | 0.188 | 0.739 | 2271 |
| 220 tokens | 0.788 | 0.606 | 0.603 | 0.194 | 0.729 | 1283 |

- 400 tokens, truncated − 400 tokens, windowed, moments found: **-0.059**, 95% interval -0.103 to -0.015
- 220 tokens − 400 tokens, windowed, moments found: **-0.091**, 95% interval -0.141 to -0.038

### E3: Embedding model

Does a model with a longer input limit search better? 139 questions, commit `6c11fe4`.

| Variant | Moments found | MRR | NDCG | Precision | Recall | Context tokens |
|---|---|---|---|---|---|---|
| MiniLM (254 tokens) | 0.879 | 0.695 | 0.693 | 0.213 | 0.847 | 2302 |
| BGE small (510 tokens) | 0.823 | 0.695 | 0.662 | 0.194 | 0.757 | 2297 |

- BGE small (510 tokens) − MiniLM (254 tokens), moments found: **-0.056**, 95% interval -0.095 to -0.012

### E4: Retrieval strategy

Do keyword search, fusion, and reranking improve on vector search? 139 questions, commit `c849111`.

| Variant | Moments found | MRR | NDCG | Precision | Recall | Context tokens | Mean ms | p95 ms |
|---|---|---|---|---|---|---|---|---|
| vector | 0.879 | 0.695 | 0.693 | 0.213 | 0.847 | 2302 | 14 | 19 |
| bm25 | 0.920 | 0.797 | 0.789 | 0.225 | 0.884 | 2323 | 0.2 | 0.2 |
| hybrid | 0.959 | 0.805 | 0.796 | 0.233 | 0.917 | 2323 | 14 | 24 |
| hybrid_reranked | 0.932 | 0.757 | 0.758 | 0.233 | 0.897 | 2313 | 1014 | 1883 |

- bm25 − vector, moments found: **+0.041**, 95% interval -0.005 to +0.091 (inconclusive)
- hybrid − vector, moments found: **+0.080**, 95% interval +0.044 to +0.120
- hybrid_reranked − vector, moments found: **+0.053**, 95% interval +0.003 to +0.103

### E5: Number of passages

How many passages should be returned, and how many considered? 139 questions, commit `2d0a515`.

| Variant | Moments found | MRR | NDCG | Precision | Recall | Context tokens |
|---|---|---|---|---|---|---|
| top 3 of 30 | 0.843 | 0.791 | 0.747 | 0.393 | 0.803 | 1167 |
| top 6 of 10 | 0.941 | 0.804 | 0.794 | 0.231 | 0.902 | 2314 |
| top 6 of 30 | 0.959 | 0.805 | 0.796 | 0.233 | 0.917 | 2323 |
| top 6 of 60 | 0.959 | 0.805 | 0.796 | 0.233 | 0.917 | 2323 |
| top 10 of 30 | 0.982 | 0.806 | 0.815 | 0.151 | 0.962 | 3870 |

- top 3 of 30 − top 6 of 30, moments found: **-0.116**, 95% interval -0.155 to -0.075
- top 6 of 10 − top 6 of 30, moments found: **-0.018**, 95% interval -0.038 to +0.000 (inconclusive)
- top 6 of 60 − top 6 of 30, moments found: **+0.000**, 95% interval +0.000 to +0.000 (inconclusive)
- top 10 of 30 − top 6 of 30, moments found: **+0.023**, 95% interval +0.009 to +0.038

### E6: Context size

How much text must the language model be given? 139 questions, commit `6c11fe4`.

| Variant | Moments found | MRR | NDCG | Precision | Recall | Context tokens |
|---|---|---|---|---|---|---|
| 800 tokens | 0.785 | 0.770 | 0.712 | 0.511 | 0.722 | 787 |
| 1600 tokens | 0.878 | 0.795 | 0.763 | 0.308 | 0.838 | 1566 |
| 2400 tokens | 0.959 | 0.805 | 0.796 | 0.229 | 0.917 | 2351 |
| 4000 tokens | 0.982 | 0.806 | 0.815 | 0.148 | 0.962 | 3923 |
| 6400 tokens | 0.993 | 0.806 | 0.822 | 0.096 | 0.981 | 6267 |

- 800 tokens − 2400 tokens, moments found: **-0.174**, 95% interval -0.221 to -0.125
- 1600 tokens − 2400 tokens, moments found: **-0.082**, 95% interval -0.122 to -0.043
- 4000 tokens − 2400 tokens, moments found: **+0.023**, 95% interval +0.009 to +0.038
- 6400 tokens − 2400 tokens, moments found: **+0.034**, 95% interval +0.019 to +0.050

### E7: Answer quality

Do the grounded prompt and the citation checks make answers more trustworthy? 48 questions, commit `dc078a5`.

| Variant | Faithful | Agrees with expected | Relevance | Quotes real | Timestamps | Answered | Declined | Mean ms | Tokens in | Tokens out | USD |
|---|---|---|---|---|---|---|---|---|---|---|---|
| basic prompt | 1.000 | 0.983 | 0.701 | 0.989 | 0.641 | 0.967 | 1.000 | 2220 | 2464 | 231 | 0.0013 |
| grounded prompt | 1.000 | 1.000 | 0.698 | 1.000 | 0.746 | 0.933 | 1.000 | 1943 | 2662 | 167 | 0.0012 |
| grounded with checks | 1.000 | 1.000 | 0.698 | 1.000 | 0.746 | 0.933 | 1.000 | 1742 | 2322 | 161 | 0.0011 |

- grounded prompt − basic prompt, faithful: **+0.000**, 95% interval +0.000 to +0.000 (inconclusive)
- grounded prompt − basic prompt, quotes real: **+0.012**, 95% interval +0.000 to +0.042 (inconclusive)
- grounded prompt − basic prompt, declined: **+0.000**, 95% interval +0.000 to +0.000 (inconclusive)
- grounded prompt − basic prompt, answered: **-0.033**, 95% interval -0.130 to +0.000 (inconclusive)
- grounded prompt − basic prompt, agrees with expected: **+0.000**, 95% interval +0.000 to +0.000 (inconclusive)
- grounded with checks − basic prompt, faithful: **+0.000**, 95% interval +0.000 to +0.000 (inconclusive)
- grounded with checks − basic prompt, quotes real: **+0.012**, 95% interval +0.000 to +0.042 (inconclusive)
- grounded with checks − basic prompt, declined: **+0.000**, 95% interval +0.000 to +0.000 (inconclusive)
- grounded with checks − basic prompt, answered: **-0.033**, 95% interval -0.130 to +0.000 (inconclusive)
- grounded with checks − basic prompt, agrees with expected: **+0.000**, 95% interval +0.000 to +0.000 (inconclusive)

### E8: Retrieval inside the right lecture

How do the strategies compare when the student has already chosen the lecture? 139 questions, commit `c849111`.

| Variant | Moments found | MRR | NDCG | Precision | Recall | Context tokens | Mean ms | p95 ms |
|---|---|---|---|---|---|---|---|---|
| vector | 0.969 | 0.775 | 0.800 | 0.231 | 0.956 | 2251 | 13 | 19 |
| bm25 | 0.978 | 0.827 | 0.838 | 0.234 | 0.957 | 2167 | 1.0 | 1.6 |
| hybrid | 0.977 | 0.808 | 0.829 | 0.234 | 0.962 | 2246 | 13 | 17 |
| hybrid_reranked | 0.978 | 0.840 | 0.849 | 0.235 | 0.965 | 2256 | 458 | 758 |

- bm25 − vector, mrr: **+0.052**, 95% interval -0.021 to +0.126 (inconclusive)
- hybrid − vector, mrr: **+0.032**, 95% interval -0.002 to +0.068 (inconclusive)
- hybrid_reranked − vector, mrr: **+0.065**, 95% interval -0.001 to +0.126 (inconclusive)
<!-- results:end -->
