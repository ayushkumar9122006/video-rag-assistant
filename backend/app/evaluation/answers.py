"""Experiment E7: do the grounded prompt and the citation checks improve answers?

    python -m app.evaluation.answers --split dev --captions ../../3b1b/captions
    python -m app.evaluation.answers --calibrate --split dev --captions ...

Calls the configured language model, which costs tokens. Answers are kept in data/processed/ for
hand checking. They can contain transcript text, so they are not committed.
"""

import argparse
import hashlib
import json
import logging
import random
import statistics
import threading
import time
from collections import defaultdict
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path
from typing import Any

import numpy as np
from pydantic import BaseModel, Field, ValidationError

from app.config import get_settings
from app.embeddings.sentence_transformer import get_embedder
from app.errors import AppError
from app.evaluation.dataset import Question, load_benchmark, load_documents
from app.evaluation.experiments import (
    BENCHMARK,
    Row,
    Rows,
    default_chunking,
    print_summary,
    save,
)
from app.evaluation.lab import Corpus
from app.llm.base import LLM, ChatMessage, Completion, Usage, generate
from app.llm.openai_compatible import get_llm
from app.rag import prompts
from app.rag.citations import cite_quote, format_sources
from app.rag.pipeline import AnswerDraft, answer_question, select_context
from app.retrieval.reranker import get_reranker
from app.retrieval.types import RetrievalConfig

VARIANTS: dict[str, dict[str, Any]] = {
    "basic prompt": {"prompt": "basic", "verify": False},
    "grounded prompt": {"prompt": "grounded", "verify": False},
    "grounded with checks": {"prompt": "grounded", "verify": True},
}
TOLERANCE_S = 15.0
# Paid-tier list prices in USD per million tokens, from third-party price lists read on 2026-12-26.
# Google's own price page was not reachable. Output includes thinking tokens.
PRICES = {"gemini-3.5-flash-lite": (0.30, 2.50)}

JUDGE_VERSION = "judge-1"
_JUDGE = """\
You check a tutor's answer. You receive lecture excerpts, a student's question, a reference \
answer, and the tutor's answer as numbered claims.

- supported: for each claim in order, true only if the excerpts state or directly imply all of it. \
Your own knowledge does not count. A claim that is true but absent from the excerpts is false.
- correctness: 1 if the tutor's answer agrees with the reference answer on its main point, 0.5 if \
it is partly right or misses a main part, 0 if it is wrong or does not answer.
- implied_questions: three different questions that the tutor's answer would answer."""


class Judgement(BaseModel):
    supported: list[bool]
    correctness: float = Field(ge=0, le=1)
    implied_questions: list[str]


class Recorder:
    """Keeps the last reply, to score drafts that the app would have withheld or rendered."""

    def __init__(self, inner: LLM) -> None:
        self._inner = inner
        self.last: str | None = None

    def complete(
        self, messages: Sequence[ChatMessage], schema: dict[str, Any], max_tokens: int
    ) -> Completion:
        completion = self._inner.complete(messages, schema, max_tokens)
        self.last = completion.text
        return completion


class PacedLLM:
    """Stays under the provider's rate limit and saves replies, so a stopped run can continue."""

    def __init__(self, inner: LLM, per_minute: int, cache: Path) -> None:
        self._inner = inner
        self._gap = 60 / per_minute
        self._next = 0.0
        self._lock = threading.Lock()
        self._cache = cache
        lines = cache.read_text().splitlines() if cache.exists() else []
        self._saved = {row["key"]: row["reply"] for row in map(json.loads, lines)}

    def complete(
        self, messages: Sequence[ChatMessage], schema: dict[str, Any], max_tokens: int
    ) -> Completion:
        request = json.dumps([get_settings().llm_model, messages, schema, max_tokens])
        key = hashlib.sha256(request.encode()).hexdigest()
        if key in self._saved:
            return Completion(**self._saved[key])
        with self._lock:
            now = time.monotonic()
            start = max(now, self._next)
            self._next = start + self._gap
        time.sleep(start - now)
        completion = self._inner.complete(messages, schema, max_tokens)
        with self._lock:
            self._saved[key] = asdict(completion)
            with self._cache.open("a") as file:
                file.write(json.dumps({"key": key, "reply": self._saved[key]}) + "\n")
        return completion


def sample(questions: Sequence[Question], answerable: int, seed: int = 0) -> list[Question]:
    """All unanswerable questions, and an even share of each other category."""
    groups: dict[str, list[Question]] = defaultdict(list)
    for q in questions:
        groups[q.category].append(q)
    chosen = groups.pop("unanswerable", [])
    rng = random.Random(seed)
    for group in groups.values():
        rng.shuffle(group)
    picked: list[Question] = []
    while len(picked) < answerable and any(groups.values()):
        for name in sorted(groups):
            if groups[name] and len(picked) < answerable:
                picked.append(groups[name].pop())
    return sorted([*picked, *chosen], key=lambda q: q.id)


def cost(usage: Usage) -> float | None:
    price = PRICES.get(get_settings().llm_model)
    if price is None:
        return None
    return (usage.input_tokens * price[0] + usage.output_tokens * price[1]) / 1e6


def score_answer(
    corpus: Corpus, question: Question, variant: str, config: RetrievalConfig, llm: LLM
) -> tuple[Row, dict[str, Any]]:
    reranker = get_reranker(get_settings().reranker_model)
    recorder = Recorder(llm)
    titles = {corpus.number[v]: corpus.titles[corpus.number[v]] for v in question.videos}
    config = config.for_videos(len(question.videos))
    answer = answer_question(
        question.question,
        search=lambda query: corpus.search(
            question, config, reranker, whole_split=False, query=query
        ),
        config=config,
        llm=recorder,
        titles=titles,
        **VARIANTS[variant],
    )
    answered = answer.outcome == "answered"
    row: Row = {
        "input_tokens": answer.usage.input_tokens,
        "output_tokens": answer.usage.output_tokens,
        "total_latency_ms": answer.timings_ms["total"] + answer.usage.latency_ms,
        "answered_answerable" if question.answerable else "declined_unanswerable": float(
            answered == question.answerable
        ),
    }
    if (price := cost(answer.usage)) is not None:
        row["cost_usd"] = price
    log: dict[str, Any] = {
        "question": question.model_dump(),
        "variant": variant,
        "outcome": answer.outcome,
        "reason": answer.reason,
        "content": answer.content,
    }
    if not answered or recorder.last is None:
        return row, log
    draft = AnswerDraft.model_validate_json(recorder.last)
    context = select_context(answer.hits, config.context_tokens, titles)
    sources = {s.label: s for s in context}
    backed = [
        any(
            e.source_id in sources and cite_quote(sources[e.source_id], e.quote) for e in c.evidence
        )
        for c in draft.claims
    ]
    row["evidence_support"] = statistics.mean(backed)
    if question.answerable:
        labels = [s.moment for s in [*question.spans, *question.also_relevant]]
        times = [(corpus.lectures[c.video_id - 1].youtube_id, c.start) for c in answer.citations]
        if times:
            row["timestamp_accuracy"] = statistics.mean(
                any(
                    m.video == v and m.start - TOLERANCE_S <= t <= m.end + TOLERANCE_S
                    for m in labels
                )
                for v, t in times
            )
    claims = [c.text for c in draft.claims]
    numbered = "\n".join(f"{i}. {t}" for i, t in enumerate(claims, 1))
    judgement = generate(
        llm,
        [
            {"role": "system", "content": _JUDGE},
            {
                "role": "user",
                "content": f"{format_sources(context)}\n\nQuestion: {question.question}\n"
                f"Reference answer: {question.expected_answer or 'The lecture does not say.'}\n"
                f"Tutor's claims:\n{numbered}",
            },
        ],
        Judgement,
        check=lambda j: (
            []
            if len(j.supported) == len(claims) and len(j.implied_questions) == 3
            else [f"supported needs {len(claims)} values and implied_questions needs 3"]
        ),
    )
    row["faithfulness"] = statistics.mean(judgement.supported)
    if question.answerable:
        row["correctness"] = judgement.correctness
        embedder = corpus.embedder
        wanted = embedder.embed_query(question.question)
        row["answer_relevance"] = float(
            np.mean([embedder.embed_query(q) @ wanted for q in judgement.implied_questions])
        )
    return row, log | {
        "claims": [c.model_dump() for c in draft.claims],
        "quotes_found": backed,
        "judgement": judgement.model_dump(),
        "citations": [{"start": c.start, "end": c.end} for c in answer.citations],
        "context": format_sources(context),
    }


def calibrate(corpus: Corpus, questions: Sequence[Question]) -> None:
    """Show how the best scores separate answerable from unanswerable questions."""
    reranker = get_reranker(get_settings().reranker_model)
    scores: dict[bool, list[tuple[float, float, str]]] = {True: [], False: []}
    for q in questions:
        config = RetrievalConfig().for_videos(len(q.videos))
        result = corpus.search(q, config, reranker, whole_split=False)
        best = max(h.stages["rerank"].score for h in result.hits)
        scores[q.answerable].append((best, result.best_cosine or 0.0, q.question))
    for answerable, found in scores.items():
        print("answerable" if answerable else "unanswerable", len(found))
        for best, cosine, text in sorted(found)[: 12 if answerable else 40]:
            print(f"  rerank {best:7.2f}  cosine {cosine:.2f}  {text}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=["dev", "test"], default="dev")
    parser.add_argument("--captions", type=Path, required=True)
    parser.add_argument("--answerable", type=int, default=30, help="answerable questions to sample")
    parser.add_argument("--per-minute", type=int, default=12, help="language model requests")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--calibrate", action="store_true", help="print scores; no LLM calls")
    args = parser.parse_args()
    logging.disable(logging.WARNING)
    benchmark = load_benchmark(BENCHMARK)
    settings = get_settings()
    corpus = Corpus(
        benchmark,
        load_documents(benchmark, args.captions),
        args.split,
        default_chunking(),
        get_embedder(settings.embedding_model),
    )
    if args.calibrate:
        calibrate(corpus, benchmark.select(args.split))
        return
    questions = sample(benchmark.select(args.split), args.answerable)
    folder = settings.data_dir / "evaluation"
    folder.mkdir(parents=True, exist_ok=True)
    llm = PacedLLM(get_llm(), args.per_minute, folder / "llm_cache.jsonl")
    config = RetrievalConfig()
    get_reranker(settings.reranker_model).score("warm up", ["warm up"])
    tasks = [(q, v) for q in questions for v in VARIANTS]
    failures: list[str] = []

    def work(task: tuple[Question, str]) -> tuple[Row, dict[str, Any]] | None:
        for _ in range(3):
            try:
                return score_answer(corpus, *task, config, llm)
            except (AppError, ValidationError) as exc:
                problem = getattr(exc, "code", type(exc).__name__)
                if problem == "llm_rate_limited":
                    time.sleep(60)
        failures.append(f"{task[0].id} ({task[1]}): {problem}")
        return None

    with ThreadPoolExecutor(args.workers) as pool:
        results = list(pool.map(work, tasks))
    rows: Rows = {v: {} for v in VARIANTS}
    logs = []
    for (question, variant), result in zip(tasks, results, strict=True):
        if result:
            rows[variant][question.id] = result[0]
            logs.append(result[1])
    (folder / f"E7_{args.split}.json").write_text(json.dumps(logs, indent=1, ensure_ascii=False))
    record = save(
        "E7",
        benchmark,
        args.split,
        questions,
        rows,
        {
            v: options
            | {
                "retrieval": config.model_dump(),
                "answer_prompt": prompts.ANSWER_VERSION,
                "judge_prompt": JUDGE_VERSION,
            }
            for v, options in VARIANTS.items()
        },
        {
            "answers and judge": settings.llm_model,
            "embedding": settings.embedding_model,
            "reranker": settings.reranker_model,
        },
        title="Answer quality",
        question="Do the grounded prompt and the citation checks make answers more trustworthy?",
        primary_metric="faithfulness",
        baseline="basic prompt",
        compare_metrics=[
            "faithfulness",
            "evidence_support",
            "declined_unanswerable",
            "answered_answerable",
            "correctness",
        ],
        notes=[
            "The same model wrote and judged the answers, which can make the scores too generous.",
            f"Timestamp accuracy allows {TOLERANCE_S:.0f} seconds around a labelled span. Only the "
            "main moments are labelled, so it is a lower bound.",
            "Faithfulness and evidence support cover answered questions only.",
            "Costs use third-party price lists read on 2026-12-26 and include repair calls, not "
            "the judge.",
            f"Failed after three tries and left out: {'; '.join(failures) or 'none'}.",
        ],
    )
    print_summary(record)


if __name__ == "__main__":
    main()
