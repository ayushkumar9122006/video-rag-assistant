import math

import pytest

from app.config import REPO_ROOT
from app.evaluation.dataset import load_benchmark
from app.evaluation.metrics import (
    Moment,
    bootstrap,
    is_relevant,
    paired_difference,
    retrieval_metrics,
)


def m(start, end, video="a"):
    return Moment(video, start, end)


def test_relevance_needs_half_of_the_shorter_span():
    label = m(100, 110)
    assert is_relevant(m(50, 105), label)
    assert not is_relevant(m(50, 104.9), label)
    assert is_relevant(m(104, 106), label)  # a short chunk inside the label
    assert not is_relevant(m(100, 110, "b"), label)
    assert not is_relevant(m(110, 120), label)


def test_metrics_match_a_hand_calculation():
    chunks = [m(i * 10, i * 10 + 10) for i in range(6)]
    # Chunks 1 and 4 are relevant. The ranking finds 4 in second place and misses 1.
    result = retrieval_metrics(
        [chunks[0], chunks[4], chunks[5]], chunks, [m(12, 18), m(41, 49)], [], 3
    )
    assert result["span_recall@3"] == 0.5
    assert result["precision@3"] == pytest.approx(1 / 3)
    assert result["recall@3"] == 0.5
    assert result["mrr"] == 0.5
    assert result["ndcg@3"] == pytest.approx((1 / math.log2(3)) / (1 + 1 / math.log2(3)))
    assert result["hit@3"] == 1


def test_optional_moments_help_but_are_not_required():
    chunks = [m(0, 10), m(10, 20)]
    found = retrieval_metrics([chunks[1]], chunks, [m(0, 10)], [m(10, 20)], 1)
    assert found["span_recall@1"] == 0 and found["mrr"] == 1
    missed = retrieval_metrics([chunks[0]], chunks, [m(0, 10)], [m(10, 20)], 1)
    assert missed["span_recall@1"] == 1


def test_nothing_found_scores_zero():
    assert set(retrieval_metrics([], [m(0, 5)], [m(0, 5)], [], 5).values()) == {0.0}


def test_bootstrap_resamples_whole_videos():
    values = {f"q{i}": float(i < 50) for i in range(100)}
    together = bootstrap(values, {q: "a" if v else "b" for q, v in values.items()})
    apart = bootstrap(values, {q: q for q in values})
    assert together[0] == apart[0] == 0.5
    assert together[2] - together[1] > 3 * (apart[2] - apart[1])
    assert bootstrap(values, {q: q for q in values}) == apart  # repeatable


def test_paired_difference_uses_shared_questions():
    a, b = {"1": 1.0, "2": 1.0, "3": 0.0}, {"1": 0.5, "2": 0.5}
    assert paired_difference(a, b, {"1": "x", "2": "y", "3": "z"}) == (0.5, 0.5, 0.5)


def test_committed_benchmark_is_valid():
    benchmark = load_benchmark(REPO_ROOT / "data" / "evaluation" / "benchmark.json")
    assert len(benchmark.videos) >= 20 and len(benchmark.questions) >= 200
    categories = {q.category for q in benchmark.questions}
    assert len(categories) == 6
    assert {q.category for q in benchmark.select("dev")} == categories
