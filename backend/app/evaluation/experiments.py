"""Retrieval experiments E1–E6 and E8. Answer quality (E7) is in `answers.py`.

    python -m app.evaluation.experiments E1 --split dev --captions ../../3b1b/captions

Each run writes a summary (JSON) and one row per question and variant (CSV).
"""

import argparse
import csv
import json
import logging
import os
import platform
import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from functools import cache
from pathlib import Path
from typing import Any

import numpy as np

from app.api.evaluation import Experiment
from app.chunking.chunkers import ChunkConfig
from app.config import REPO_ROOT, get_settings
from app.embeddings.sentence_transformer import SentenceTransformerEmbedder, get_embedder
from app.evaluation.dataset import Benchmark, Question, Split, load_benchmark, load_documents
from app.evaluation.lab import Corpus, RememberingReranker
from app.evaluation.metrics import bootstrap, paired_difference, retrieval_metrics
from app.preprocessing.document import TranscriptDocument
from app.rag.pipeline import select_context
from app.retrieval.reranker import get_reranker
from app.retrieval.types import RetrievalConfig

BENCHMARK = REPO_ROOT / "data" / "evaluation" / "benchmark.json"
MINILM = "sentence-transformers/all-MiniLM-L6-v2"
BGE = "BAAI/bge-small-en-v1.5"

Row = dict[str, float]
Rows = dict[str, dict[str, Row]]  # variant → question → metric → value


def default_chunking() -> ChunkConfig:
    s = get_settings()
    return ChunkConfig.model_validate(
        {"strategy": s.chunk_strategy, "size": s.chunk_size, "overlap": s.chunk_overlap}
    )


@dataclass(frozen=True)
class Variant:
    name: str
    chunking: ChunkConfig = field(default_factory=default_chunking)
    model: str = field(default_factory=lambda: get_settings().embedding_model)
    truncate: bool = False
    retrieval: RetrievalConfig = field(default_factory=RetrievalConfig)
    whole_split: bool = True
    measure_context: bool = False  # score what fits the token budget, not the top K

    def config(self) -> dict[str, Any]:
        return {
            "chunking": self.chunking.model_dump(),
            "embedding_model": self.model,
            "truncate": self.truncate,
            "retrieval": self.retrieval.model_dump(),
            "scope": "all lectures of the split" if self.whole_split else "the question's lectures",
        }


@dataclass(frozen=True)
class Plan:
    title: str
    question: str
    primary_metric: str
    baseline: str
    variants: Callable[[], list[Variant]]
    notes: tuple[str, ...] = ()
    timed: bool = False


def _chunkers() -> list[Variant]:
    vector = RetrievalConfig(strategy="vector")
    return [
        Variant(s, ChunkConfig(strategy=s, size=400, overlap=80), MINILM, retrieval=vector)
        for s in ("fixed", "sentence", "semantic")
    ]


def _truncation() -> list[Variant]:
    vector = RetrievalConfig(strategy="vector")
    long = ChunkConfig(strategy="fixed", size=400, overlap=80)
    short = ChunkConfig(strategy="fixed", size=220, overlap=44)
    return [
        Variant("400 tokens, windowed", long, MINILM, retrieval=vector),
        Variant("400 tokens, truncated", long, MINILM, True, vector),
        Variant("220 tokens", short, MINILM, retrieval=vector),
    ]


def _models() -> list[Variant]:
    vector = RetrievalConfig(strategy="vector")
    return [
        Variant("MiniLM (254 tokens)", model=MINILM, retrieval=vector),
        Variant("BGE small (510 tokens)", model=BGE, retrieval=vector),
    ]


def _strategies(whole_split: bool = True) -> list[Variant]:
    names = ("vector", "bm25", "hybrid", "hybrid_reranked")
    return [
        Variant(
            s, retrieval=RetrievalConfig.model_validate({"strategy": s}), whole_split=whole_split
        )
        for s in names
    ]


def _depth() -> list[Variant]:
    return [
        Variant(f"top {k} of {n}", retrieval=RetrievalConfig(top_k=k, candidate_k=n))
        for k, n in [(3, 30), (6, 10), (6, 30), (6, 60), (10, 30)]
    ]


def _budgets() -> list[Variant]:
    return [
        Variant(
            f"{budget} tokens",
            retrieval=RetrievalConfig(top_k=20, context_tokens=budget),
            measure_context=True,
        )
        for budget in (800, 1600, 2400, 4000, 6400)
    ]


PLANS = {
    "E1": Plan(
        "Chunking strategy",
        "Which way of splitting transcripts finds the labelled moments best?",
        "span_recall@6",
        "fixed",
        _chunkers,
        ("Compare context tokens too: longer chunks cover more by default.",),
    ),
    "E2": Plan(
        "Embedding long chunks",
        "What is lost if text beyond the model's 254-token limit is silently cut off?",
        "span_recall@6",
        "400 tokens, windowed",
        _truncation,
    ),
    "E3": Plan(
        "Embedding model",
        "Does a model with a longer input limit search better?",
        "span_recall@6",
        "MiniLM (254 tokens)",
        _models,
    ),
    "E4": Plan(
        "Retrieval strategy",
        "Do keyword search, fusion, and reranking improve on vector search?",
        "span_recall@6",
        "vector",
        _strategies,
        timed=True,
        notes=("Times were measured on a CPU, one question at a time.",),
    ),
    "E5": Plan(
        "Number of passages",
        "How many passages should be returned, and how many considered?",
        "span_recall",
        "top 6 of 30",
        _depth,
        ("Names show the passages returned and the candidates taken from each search.",),
    ),
    "E6": Plan(
        "Context size",
        "How much text must the language model be given?",
        "span_recall",
        "2400 tokens",
        _budgets,
        ("Passages are taken in rank order until the token budget is spent.",),
    ),
    "E8": Plan(
        "Retrieval inside the right lecture",
        "How do the strategies compare when the student has already chosen the lecture?",
        "mrr",
        "vector",
        lambda: _strategies(False),
        timed=True,
        notes=(
            "These lectures have few chunks, so the top 6 often cover most of a lecture and "
            "recall is high for every strategy. MRR shows the order better.",
        ),
    ),
}


def git_commit() -> str:
    def git(*args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=REPO_ROOT, check=True, capture_output=True, text=True
        ).stdout.strip()

    dirty = git("status", "--porcelain", "--", "backend/app", "data/evaluation")
    return git("rev-parse", "HEAD") + ("-dirty" if dirty else "")


def environment() -> dict[str, str]:
    import faiss
    import sentence_transformers
    import torch

    return {
        "python": platform.python_version(),
        "torch": torch.__version__,
        "sentence_transformers": sentence_transformers.__version__,
        "faiss": faiss.__version__,
        "cpu_cores": str(os.cpu_count()),
        "machine": platform.machine(),
    }


def summarize(rows: Rows, cluster: dict[str, str]) -> dict[str, dict[str, dict[str, float]]]:
    summary: dict[str, dict[str, dict[str, float]]] = {}
    for name, by_question in rows.items():
        metrics = {m: None for row in by_question.values() for m in row}
        summary[name] = {}
        for metric in metrics:
            values = {q: row[metric] for q, row in by_question.items() if metric in row}
            mean, low, high = bootstrap(values, cluster)
            summary[name][metric] = {"mean": mean, "low": low, "high": high}
            if metric.endswith("latency_ms"):
                p95 = float(np.percentile(list(values.values()), 95))
                summary[name][metric.replace("latency", "latency_p95")] = {"mean": p95}
    return summary


def compare(
    rows: Rows, baseline: str, metrics: Sequence[str], cluster: dict[str, str]
) -> list[dict[str, Any]]:
    """Paired differences from the baseline."""

    def column(name: str, metric: str) -> dict[str, float]:
        return {q: row[metric] for q, row in rows[name].items() if metric in row}

    found = []
    for name in rows:
        if name == baseline:
            continue
        for metric in metrics:
            a, b = column(name, metric), column(baseline, metric)
            if not a.keys() & b.keys():
                continue
            mean, low, high = paired_difference(a, b, cluster)
            conclusive = low > 0 or high < 0
            found.append(
                {
                    "variant": name,
                    "baseline": baseline,
                    "metric": metric,
                    "difference": mean,
                    "low": low,
                    "high": high,
                    "conclusive": conclusive,
                }
            )
    return found


def describe(c: dict[str, Any]) -> str:
    verdict = "" if c["conclusive"] else ", inconclusive"
    metric = c["metric"].replace("_", " ").replace("@", " at ")
    return (
        f"{c['variant']} vs {c['baseline']}, {metric}: {c['difference']:+.3f} "
        f"(95% interval {c['low']:+.3f} to {c['high']:+.3f}{verdict})."
    )


def save(
    name: str,
    benchmark: Benchmark,
    split: Split,
    questions: Sequence[Question],
    rows: Rows,
    configs: dict[str, dict[str, Any]],
    models: dict[str, str],
    *,
    title: str,
    question: str,
    primary_metric: str,
    baseline: str,
    compare_metrics: Sequence[str],
    notes: Sequence[str],
) -> dict[str, Any]:
    cluster = {q.id: q.videos[0] for q in questions}
    comparisons = compare(rows, baseline, compare_metrics, cluster)
    record = {
        "id": name,
        "title": title,
        "question": question,
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "git_commit": git_commit(),
        "dataset": {
            "name": benchmark.name,
            "version": benchmark.version,
            "content_hash": benchmark.content_hash,
            "split": split,
            "questions": len(questions),
            "videos": len({v for q in questions for v in q.videos}),
            "review_status": benchmark.review_status,
        },
        "models": models,
        "environment": environment(),
        "seed": 0,
        "primary_metric": primary_metric,
        "variants": [
            {"name": v, "config": configs[v], "questions": len(rows[v]), "metrics": metrics}
            for v, metrics in summarize(rows, cluster).items()
        ],
        "comparisons": comparisons,
        "notes": [describe(c) for c in comparisons if c["metric"] == primary_metric] + list(notes),
    }
    Experiment.model_validate(record)  # what is saved must be readable by the dashboard
    folder = get_settings().experiments_dir
    folder = folder if split == "test" else folder / split
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{name}.json").write_text(json.dumps(record, indent=1, ensure_ascii=False) + "\n")
    columns = list(dict.fromkeys(m for r in rows.values() for row in r.values() for m in row))
    category = {q.id: q.category for q in questions}
    with (folder / f"{name}_questions.csv").open("w", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["variant", "question", "category", *columns])
        for variant, by_question in rows.items():
            for qid, row in by_question.items():
                values = [f"{row[c]:.6g}" if c in row else "" for c in columns]
                writer.writerow([variant, qid, category[qid], *values])
    return record


def measure(
    corpus: Corpus, question: Question, variant: Variant, reranker: Any, timed: bool, by_k: bool
) -> Row:
    config = variant.retrieval
    result = corpus.search(question, config, reranker, whole_split=variant.whole_split)
    passages = [h.passage for h in result.hits]
    if variant.measure_context:
        kept = {
            s.passage.chunk_id
            for s in select_context(result.hits, config.context_tokens, corpus.titles)
        }
        passages = [p for p in passages if p.chunk_id in kept]
    k = max(1, len(passages)) if variant.measure_context else config.top_k
    metrics = retrieval_metrics(
        [corpus.moment(p) for p in passages],
        [corpus.moment(p) for p in corpus.chunks(None if variant.whole_split else question.videos)],
        [s.moment for s in question.spans],
        [s.moment for s in question.also_relevant],
        k,
    )
    # When K itself varies, metrics share a name so that variants can be compared.
    row = metrics if by_k else {m.split("@")[0]: v for m, v in metrics.items()}
    row["context_tokens"] = float(sum(p.tokens for p in passages))
    if timed:
        row["latency_ms"] = result.timings_ms["total"]
    return row


def run(name: str, benchmark: Benchmark, documents: dict[str, TranscriptDocument], split: Split):
    plan = PLANS[name]
    questions = [q for q in benchmark.select(split) if q.answerable]
    real = get_reranker(get_settings().reranker_model)
    real.score("warm up", ["warm up"])
    reranker = real if plan.timed else RememberingReranker(real)

    @cache
    def corpus(chunking: ChunkConfig, model: str, truncate: bool) -> Corpus:
        embedder = (
            SentenceTransformerEmbedder(model, truncate=True) if truncate else get_embedder(model)
        )
        return Corpus(benchmark, documents, split, chunking, embedder)

    rows: Rows = {}
    variants = plan.variants()
    models = (
        {"reranker": real.name}
        if any(v.retrieval.strategy == "hybrid_reranked" for v in variants)
        else {}
    )
    chunks = {}
    for v in variants:
        c = corpus(v.chunking, v.model, v.truncate)
        c.embedder.embed_query("warm up")
        models[f"embedding ({v.model.split('/')[-1]})"] = f"{v.model}@{c.embedder.revision[:8]}"
        chunks[v.name] = len(c.chunks())
        rows[v.name] = {
            q.id: measure(c, q, v, reranker, plan.timed, name not in ("E5", "E6"))
            for q in questions
        }
    return save(
        name, benchmark, split, questions, rows,
        {v.name: v.config() | {"chunks": chunks[v.name]} for v in variants},
        models,
        title=plan.title, question=plan.question, primary_metric=plan.primary_metric,
        baseline=plan.baseline, compare_metrics=[plan.primary_metric, "mrr", "context_tokens"]
        if plan.primary_metric != "mrr" else ["mrr", "context_tokens"],
        notes=plan.notes,
    )  # fmt: skip


def print_summary(record: dict[str, Any]) -> None:
    print(f"\n{record['id']} {record['title']} ({record['dataset']['split']})")
    for v in record["variants"]:
        print(
            f"  {v['name']:24}", "  ".join(f"{m} {e['mean']:.3f}" for m, e in v["metrics"].items())
        )
    for c in record["comparisons"]:
        print("   ", describe(c))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("experiments", nargs="+", choices=sorted(PLANS))
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    parser.add_argument("--captions", type=Path, required=True, help="local copy of 3b1b/captions")
    args = parser.parse_args()
    logging.disable(logging.INFO)
    benchmark = load_benchmark(BENCHMARK)
    documents = load_documents(benchmark, args.captions)
    for name in args.experiments:
        print_summary(run(name, benchmark, documents, args.split))


if __name__ == "__main__":
    main()
