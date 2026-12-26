"""The individual search and ranking steps. Each is a plain function, testable on its own."""

import heapq
from collections.abc import Hashable, Sequence

import numpy as np
from rank_bm25 import BM25Okapi

from app.embeddings.base import Vectors
from app.preprocessing.text import terms
from app.retrieval.types import Passage, VideoIndex

Ranked = list[tuple[Passage, float]]


def _best(scored: Sequence[tuple[Passage, float]], n: int) -> Ranked:
    """Highest scores first. Ties break on chunk ID so results are repeatable."""
    return heapq.nsmallest(n, scored, key=lambda item: (-item[1], item[0].chunk_id))


def dense_search(videos: Sequence[VideoIndex], query: Vectors, n: int) -> Ranked:
    """Exact cosine search. A passage scores as its best window."""
    found: list[tuple[Passage, float]] = []
    for video in videos:
        best: dict[int, float] = {}
        # n passages can occupy at most n × max_windows places in the vector ranking.
        for vector_id, score in video.vectors.search(query, n * video.max_windows):
            position = video.owners[vector_id]
            best[position] = max(score, best.get(position, -2.0))
        found += [(video.passages[p], s) for p, s in best.items()]
    return _best(found, n)


class KeywordIndex:
    """BM25 over all selected videos together, so that scores are comparable between them."""

    def __init__(self, videos: Sequence[VideoIndex]) -> None:
        self.passages = [p for v in videos for p in v.passages]
        documents = [terms(p.text) for p in self.passages]
        self._vocabulary = [set(d) for d in documents]
        self._bm25 = BM25Okapi(documents) if any(documents) else None

    def search(self, query: str, n: int) -> Ranked:
        wanted = terms(query)
        if self._bm25 is None or not wanted:
            return []
        scores = self._bm25.get_scores(wanted)
        # Only passages that share a term with the query are matches.
        return _best(
            [
                (p, float(s))
                for p, s, words in zip(self.passages, scores, self._vocabulary, strict=True)
                if not words.isdisjoint(wanted)
            ],
            n,
        )


def reciprocal_rank_fusion[T: Hashable](
    rankings: Sequence[Sequence[T]], k0: int = 60
) -> list[tuple[T, float]]:
    """RRF(d) = Σⱼ 1 / (k₀ + rankⱼ(d)), with ranks starting at 1.

    An item missing from a ranking gets nothing from it. Ties keep first-seen order.
    """
    scores: dict[T, float] = {}
    for ranking in rankings:
        if len(set(ranking)) != len(ranking):
            raise ValueError("a ranking contains the same item twice")
        for rank, item in enumerate(ranking, 1):
            scores[item] = scores.get(item, 0.0) + 1 / (k0 + rank)
    return sorted(scores.items(), key=lambda pair: -pair[1])


def order_by_score(passages: Sequence[Passage], scores: Sequence[float]) -> Ranked:
    if len(passages) != len(scores) or not np.isfinite(scores).all():
        raise ValueError("the reranker returned invalid scores")
    return _best(list(zip(passages, map(float, scores), strict=True)), len(passages))
