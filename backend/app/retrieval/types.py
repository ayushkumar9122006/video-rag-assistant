from collections.abc import Sequence
from dataclasses import dataclass, field
from functools import cached_property
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.preprocessing.document import Span, TranscriptDocument
from app.retrieval.faiss_index import VectorIndex

Strategy = Literal["vector", "bm25", "hybrid", "hybrid_reranked"]


class RetrievalConfig(BaseModel):
    model_config = ConfigDict(frozen=True)

    strategy: Strategy = "hybrid"  # chosen on the dev split, see EXPERIMENTS.md
    top_k: int = Field(6, ge=1, le=30, description="Passages returned")
    candidate_k: int = Field(30, ge=1, le=200, description="Passages taken from each search")
    rerank_k: int = Field(20, ge=1, le=100, description="Passages scored by the cross-encoder")
    rrf_k0: int = Field(60, ge=1, le=1000, description="RRF constant")
    context_tokens: int = Field(2400, ge=200, le=16000, description="Context budget")
    min_per_video: int = Field(
        0, ge=0, le=5, description="Places kept for each selected video, so none is crowded out"
    )
    # Below these, nothing relevant was found. RRF scores cannot show that, so hybrid uses cosine.
    # Set on the benchmark's dev split (EXPERIMENTS.md) for the default models, low enough to keep
    # every answerable question there. They only catch questions far from the subject.
    min_cosine: float | None = Field(0.3, ge=-1, le=1)
    min_rerank_score: float | None = -9.0

    def for_videos(self, count: int) -> "RetrievalConfig":
        """With several videos, keep a place for each and make room for all of them."""
        if count < 2:
            return self
        return self.model_copy(
            update={
                "min_per_video": max(1, self.min_per_video),
                "top_k": min(30, max(self.top_k, count)),
                "context_tokens": min(16000, max(self.context_tokens, count * 500)),
            }
        )


@dataclass(frozen=True, eq=False)
class Passage:
    """A chunk with everything needed to cite it. Its video travels with it."""

    chunk_id: int
    video_id: int
    text: str
    start: float
    end: float
    tokens: int
    document: TranscriptDocument = field(repr=False)
    span: Span = field(repr=False)

    def locate(self, start: int, end: int) -> tuple[float, float]:
        """Times of a character range inside this passage."""
        return self.document.time_range(Span(self.span.start + start, self.span.start + end))


@dataclass(frozen=True, eq=False)
class VideoIndex:
    """One video's passages and vectors."""

    video_id: int
    passages: Sequence[Passage]
    vectors: VectorIndex
    owners: dict[int, int]  # FAISS ID → position in passages

    @cached_property
    def max_windows(self) -> int:
        counts: dict[int, int] = {}
        for position in self.owners.values():
            counts[position] = counts.get(position, 0) + 1
        return max(counts.values(), default=1)


@dataclass(frozen=True)
class StageScore:
    rank: int
    score: float


Stage = Literal["vector", "bm25", "rrf", "rerank"]


@dataclass
class Hit:
    passage: Passage
    stages: dict[Stage, StageScore] = field(default_factory=dict)


@dataclass
class RetrievalResult:
    hits: list[Hit]
    timings_ms: dict[str, float]
    best_cosine: float | None = None
