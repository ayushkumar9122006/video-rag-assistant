"""Retrieval metrics over time spans, and bootstrap intervals. No model or database code."""

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Moment:
    video: str
    start: float
    end: float


def is_relevant(chunk: Moment, label: Moment) -> bool:
    """They overlap by at least half of the shorter one."""
    if chunk.video != label.video:
        return False
    overlap = min(chunk.end, label.end) - max(chunk.start, label.start)
    shorter = min(chunk.end - chunk.start, label.end - label.start)
    return overlap > 0 and overlap >= 0.5 * shorter


def retrieval_metrics(
    ranked: Sequence[Moment],
    everything: Sequence[Moment],
    required: Sequence[Moment],
    also_relevant: Sequence[Moment],
    k: int,
) -> dict[str, float]:
    """Metrics for one question.

    `everything` is every chunk that could have been returned; it gives the denominator of recall.
    `also_relevant` moments count as correct when found but not as missing when absent.
    """
    if k < 1 or not required:
        raise ValueError("k must be positive and the question must have labelled spans")
    labels = [*required, *also_relevant]
    top = ranked[:k]
    gains = [any(is_relevant(c, m) for m in labels) for c in top]
    total = sum(any(is_relevant(c, m) for m in labels) for c in everything)
    ideal = sum(1 / math.log2(i + 2) for i in range(min(total, k)))
    found = sum(1 / math.log2(i + 2) for i, gain in enumerate(gains) if gain)
    covered = sum(any(is_relevant(c, m) for c in top) for m in required)
    return {
        f"span_recall@{k}": covered / len(required),
        f"precision@{k}": sum(gains) / k,
        f"recall@{k}": sum(gains) / total if total else 0.0,
        "mrr": next((1 / (i + 1) for i, gain in enumerate(gains) if gain), 0.0),
        f"ndcg@{k}": found / ideal if ideal else 0.0,
        f"hit@{k}": float(any(gains)),
    }


def bootstrap(
    values: Mapping[str, float], cluster: Mapping[str, str], rounds: int = 2000, seed: int = 0
) -> tuple[float, float, float]:
    """Mean and 95% interval, resampling whole clusters.

    Questions about one video resemble each other, so resampling them separately would make the
    interval too narrow. Keys are question IDs.
    """
    if not values:
        raise ValueError("no values")
    groups: dict[str, list[float]] = {}
    for question, value in sorted(values.items()):
        groups.setdefault(cluster[question], []).append(value)
    sums = np.array([sum(g) for g in groups.values()])
    counts = np.array([len(g) for g in groups.values()])
    picks = np.random.default_rng(seed).integers(0, len(groups), (rounds, len(groups)))
    means = sums[picks].sum(axis=1) / counts[picks].sum(axis=1)
    low, high = np.percentile(means, [2.5, 97.5])
    return float(sums.sum() / counts.sum()), float(low), float(high)


def paired_difference(
    a: Mapping[str, float], b: Mapping[str, float], cluster: Mapping[str, str]
) -> tuple[float, float, float]:
    """a − b on the questions both answered."""
    shared = a.keys() & b.keys()
    return bootstrap({q: a[q] - b[q] for q in shared}, cluster)
