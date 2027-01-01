"""Runs a retrieval strategy.

vector            dense
bm25              keyword
hybrid            dense + keyword → RRF
hybrid_reranked   dense + keyword → RRF → cross-encoder
"""

import logging
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager

from app.embeddings.base import Embedder
from app.retrieval.reranker import Reranker
from app.retrieval.search import (
    KeywordIndex,
    Ranked,
    dense_search,
    order_by_score,
    reciprocal_rank_fusion,
)
from app.retrieval.types import (
    Hit,
    Passage,
    RetrievalConfig,
    RetrievalResult,
    Stage,
    StageScore,
    VideoIndex,
)

log = logging.getLogger(__name__)


class _Run:
    def __init__(self) -> None:
        self.hits: dict[int, Hit] = {}
        self.timings: dict[str, float] = {}

    @contextmanager
    def timed(self, name: str) -> Iterator[None]:
        started = time.perf_counter()
        yield
        self.timings[name] = round((time.perf_counter() - started) * 1000, 2)

    def record(self, stage: Stage, ranked: Ranked) -> list[Passage]:
        for rank, (passage, score) in enumerate(ranked, 1):
            hit = self.hits.setdefault(passage.chunk_id, Hit(passage))
            hit.stages[stage] = StageScore(rank, score)
        return [p for p, _ in ranked]


def _first_per_video(ranking: Sequence[Passage], limit: int, per_video: int) -> list[Passage]:
    """The first `limit` passages, making room for `per_video` from every video that has any."""
    if per_video <= 0:
        return list(ranking[:limit])
    reserved: dict[int, list[Passage]] = {}
    for passage in ranking:
        places = reserved.setdefault(passage.video_id, [])
        if len(places) < per_video:
            places.append(passage)
    # If there are more videos than places, share them out one round at a time.
    rounds = [
        places[i] for i in range(per_video) for places in reserved.values() if i < len(places)
    ]
    keep = {p.chunk_id for p in rounds[:limit]}
    for passage in ranking:
        if len(keep) >= limit:
            break
        keep.add(passage.chunk_id)
    return [p for p in ranking if p.chunk_id in keep]


def retrieve(
    videos: Sequence[VideoIndex],
    query: str,
    config: RetrievalConfig,
    *,
    embedder: Embedder,
    reranker: Reranker,
    keywords: Callable[[], KeywordIndex] | None = None,
) -> RetrievalResult:
    """Search the given videos only. `keywords` lets the caller supply a cached index."""
    run = _Run()
    started = time.perf_counter()
    balanced = config.min_per_video > 0 and len(videos) > 1
    # To balance videos, every one of them must be able to reach the final ranking.
    n = sum(len(v.passages) for v in videos) if balanced else config.candidate_k
    rankings: list[list[Passage]] = []
    best_cosine = None

    if config.strategy != "bm25":
        with run.timed("embed_query"):
            vector = embedder.embed_query(query)
        with run.timed("vector"):
            dense = dense_search(videos, vector, n)
        best_cosine = dense[0][1] if dense else None
        rankings.append(run.record("vector", dense))
    if config.strategy != "vector":
        with run.timed("bm25"):
            index = keywords() if keywords else KeywordIndex(videos)
            rankings.append(run.record("bm25", index.search(query, n)))

    ranking = rankings[0]
    if len(rankings) > 1:
        with run.timed("rrf"):
            by_id = {p.chunk_id: p for r in rankings for p in r}
            fused = reciprocal_rank_fusion(
                [[p.chunk_id for p in r] for r in rankings], config.rrf_k0
            )
            ranking = run.record("rrf", [(by_id[i], s) for i, s in fused])
    per_video = config.min_per_video if balanced else 0
    if config.strategy == "hybrid_reranked":
        # Each video gets extra candidates, so reranking can choose its best passages.
        candidates = _first_per_video(
            ranking, max(config.rerank_k, 4 * len(videos) if balanced else 0), per_video * 4
        )
        with run.timed("rerank"):
            scores = reranker.score(query, [p.text for p in candidates])
            ranking = run.record("rerank", order_by_score(candidates, scores))

    chosen = _first_per_video(ranking, config.top_k, per_video)
    run.timings["total"] = round((time.perf_counter() - started) * 1000, 2)
    log.info(
        "retrieval",
        extra={
            "fields": {
                "strategy": config.strategy,
                "videos": len(videos),
                "timings_ms": run.timings,
                "hits": [
                    {
                        "chunk": p.chunk_id,
                        **{s: round(v.score, 4) for s, v in run.hits[p.chunk_id].stages.items()},
                    }
                    for p in chosen
                ],
            }
        },
    )
    return RetrievalResult([run.hits[p.chunk_id] for p in chosen], run.timings, best_cosine)


def has_evidence(result: RetrievalResult, config: RetrievalConfig) -> bool:
    """False when even the best passage scores below the calibrated threshold."""
    if not result.hits:
        return False
    if config.strategy == "hybrid_reranked" and config.min_rerank_score is not None:
        best = max(h.stages["rerank"].score for h in result.hits)
        return best >= config.min_rerank_score
    if config.min_cosine is not None and result.best_cosine is not None:
        return result.best_cosine >= config.min_cosine
    return True
