"""The benchmark file and the lectures it refers to."""

import hashlib
from functools import cached_property
from pathlib import Path
from typing import Literal, Self

from pydantic import BaseModel, model_validator

from app.evaluation.metrics import Moment
from app.ingestion.captions import parse_transcript
from app.preprocessing.document import TranscriptDocument

Split = Literal["dev", "test"]


class LabelledSpan(BaseModel):
    video_id: str
    start: float
    end: float

    @property
    def moment(self) -> Moment:
        return Moment(self.video_id, self.start, self.end)


class Question(BaseModel):
    id: str
    split: Split
    category: Literal[
        "factual", "conceptual", "mathematical", "comparative", "multi_hop", "unanswerable"
    ]
    question: str
    answerable: bool
    expected_answer: str | None
    videos: list[str]
    spans: list[LabelledSpan]
    also_relevant: list[LabelledSpan] = []

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.answerable != bool(self.spans) or self.answerable != bool(self.expected_answer):
            raise ValueError(f"{self.id}: answerable questions need spans and an expected answer")
        if any(s.video_id not in self.videos for s in self.spans):
            raise ValueError(f"{self.id}: a labelled span is outside the selected videos")
        if any(not 0 <= s.start < s.end for s in [*self.spans, *self.also_relevant]):
            raise ValueError(f"{self.id}: invalid span")
        return self


class Lecture(BaseModel):
    youtube_id: str
    title: str
    split: Split
    captions: str
    captions_sha256: str


class Benchmark(BaseModel):
    name: str
    version: str
    review_status: str
    captions_source: str
    about: str
    videos: list[Lecture]
    questions: list[Question]

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        split = {v.youtube_id: v.split for v in self.videos}
        if len(split) != len(self.videos) or len({q.id for q in self.questions}) != len(
            self.questions
        ):
            raise ValueError("duplicate video or question ID")
        for q in self.questions:
            if any(split.get(v) != q.split for v in q.videos):
                raise ValueError(f"{q.id}: uses a video from another split")
        return self

    @cached_property
    def content_hash(self) -> str:
        return hashlib.sha256(self.model_dump_json().encode()).hexdigest()[:16]

    def select(self, split: Split) -> list[Question]:
        return [q for q in self.questions if q.split == split]


def load_benchmark(path: Path) -> Benchmark:
    return Benchmark.model_validate_json(path.read_bytes())


def load_documents(benchmark: Benchmark, captions: Path) -> dict[str, TranscriptDocument]:
    """Read captions from a local copy. A changed file would invalidate the labels, so stop."""
    documents = {}
    for video in benchmark.videos:
        raw = (captions / video.captions).read_bytes()
        if hashlib.sha256(raw).hexdigest() != video.captions_sha256:
            raise ValueError(f"{video.captions} differs from the version that was labelled")
        documents[video.youtube_id] = TranscriptDocument(parse_transcript(raw))
    return documents
