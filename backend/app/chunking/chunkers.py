"""Three ways to split a transcript. All return character spans of the document.

Because a chunk is a span, its text and times always follow from the original segments.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise
from typing import Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.embeddings.base import Embedder, Tokenizer, windows
from app.preprocessing.document import Span, TranscriptDocument

ChunkStrategy = Literal["fixed", "sentence", "semantic"]


class ChunkConfig(BaseModel):
    model_config = ConfigDict(frozen=True)

    strategy: ChunkStrategy = "fixed"
    size: int = Field(400, ge=20, le=2000, description="Maximum tokens per chunk")
    overlap: int = Field(80, ge=0, description="Tokens shared by neighbours; unused by semantic")
    # Semantic only: split where similarity drops into the lowest (100 - percentile)%.
    breakpoint_percentile: float = Field(85, ge=50, le=99)
    min_size: int = Field(100, ge=1, description="Semantic only: smallest chunk before a split")

    @model_validator(mode="after")
    def _overlap_fits(self) -> "ChunkConfig":
        if self.overlap > self.size // 2:
            raise ValueError("overlap must be at most half of size")
        return self


@dataclass(frozen=True, slots=True)
class _Unit:
    span: Span
    tokens: int


def _count_tokens(offsets: Sequence[tuple[int, int]], spans: Sequence[Span]) -> list[_Unit]:
    starts = np.array([a for a, _ in offsets])
    return [
        _Unit(s, int(np.searchsorted(starts, s.end) - np.searchsorted(starts, s.start)))
        for s in spans
    ]


def _words(text: str, span: Span) -> list[Span]:
    result, cursor = [], span.start
    for word in text[span.start : span.end].split(" "):
        if word:
            result.append(Span(cursor, cursor + len(word)))
        cursor += len(word) + 1
    return result


def _pack(units: Sequence[_Unit], size: int, overlap: int) -> list[Span]:
    """Fill chunks up to `size` tokens, starting each up to `overlap` tokens back."""
    chunks: list[Span] = []
    i = 0
    while i < len(units):
        j, total = i, 0
        while j < len(units) and (j == i or total + units[j].tokens <= size):
            total += units[j].tokens
            j += 1
        chunks.append(Span(units[i].span.start, units[j - 1].span.end))
        if j == len(units):
            break
        back, shared = j, 0
        # Always move forward by at least one unit.
        while back - 1 > i and shared + units[back - 1].tokens <= overlap:
            back -= 1
            shared += units[back].tokens
        # Shared units must leave room for something new, or the next chunk would only repeat.
        while back < j and shared + units[j].tokens > size:
            shared -= units[back].tokens
            back += 1
        i = back
    return chunks


def _split_long(
    text: str, offsets: Sequence[tuple[int, int]], spans: Sequence[Span], size: int
) -> list[_Unit]:
    """Count tokens, breaking any sentence longer than a whole chunk at word boundaries."""
    result: list[_Unit] = []
    for unit in _count_tokens(offsets, spans):
        if unit.tokens <= size:
            result.append(unit)
        else:
            pieces = _pack(_count_tokens(offsets, _words(text, unit.span)), size, 0)
            result += _count_tokens(offsets, pieces)
    return result


def _semantic(
    document: TranscriptDocument, units: Sequence[_Unit], config: ChunkConfig, embedder: Embedder
) -> list[Span]:
    if len(units) < 3:
        return _pack(units, config.size, 0)
    # Each sentence is embedded with its neighbours, since one short sentence says little.
    contexts = []
    for i in range(len(units)):
        around = document.text[
            units[max(0, i - 1)].span.start : units[min(len(units) - 1, i + 1)].span.end
        ]
        contexts.append(windows(embedder, around, embedder.max_tokens, 0)[0])
    vectors = embedder.embed_documents(contexts)
    distances = 1 - np.sum(vectors[:-1] * vectors[1:], axis=1)
    threshold = np.percentile(distances, config.breakpoint_percentile)

    groups: list[list[_Unit]] = [[]]
    for i, unit in enumerate(units):
        groups[-1].append(unit)
        long_enough = sum(u.tokens for u in groups[-1]) >= config.min_size
        if i < len(distances) and distances[i] >= threshold and long_enough:
            groups.append([])
    if len(groups) > 1 and sum(u.tokens for u in groups[-1]) < config.min_size:
        tail = groups.pop()
        groups[-1] += tail
    return [span for group in groups if group for span in _pack(group, config.size, 0)]


def chunk_document(
    document: TranscriptDocument,
    config: ChunkConfig,
    tokenizer: Tokenizer,
    embedder: Embedder | None = None,
) -> list[Span]:
    text = document.text
    if not text:
        return []
    offsets = tokenizer.offsets(text)
    if config.strategy == "fixed":
        units = _count_tokens(offsets, _words(text, Span(0, len(text))))
        return _pack(units, config.size, config.overlap)
    units = _split_long(text, offsets, document.sentences(), config.size)
    if config.strategy == "sentence":
        return _pack(units, config.size, config.overlap)
    if embedder is None:
        raise ValueError("semantic chunking needs an embedder")
    return _semantic(document, units, config, embedder)


def covers(document: TranscriptDocument, spans: Sequence[Span]) -> bool:
    """True if the spans are ordered and leave out nothing but spaces."""
    if not spans:
        return not document.text
    gaps = [document.text[: spans[0].start], document.text[spans[-1].end :]]
    gaps += [document.text[a.end : b.start] for a, b in pairwise(spans) if b.start > a.end]
    ordered = all(a.start < b.start and a.end < b.end for a, b in pairwise(spans))
    return ordered and not any(g.strip() for g in gaps)
