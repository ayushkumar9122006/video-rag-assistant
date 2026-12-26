"""Deterministic stand-ins for the models."""

import hashlib
import json
import re
from collections.abc import Sequence

import numpy as np

from app.embeddings.base import TextTooLong
from app.llm.base import Completion
from app.preprocessing.document import Span, TranscriptDocument
from app.preprocessing.types import Segment
from app.retrieval.faiss_index import VectorIndex
from app.retrieval.types import Passage, VideoIndex

SYNONYMS = {"automobile": "car", "cars": "car", "slope": "gradient"}


class FakeEmbedder:
    """Hashes words into a vector, so texts sharing words (or listed synonyms) are similar."""

    name = "fake"
    revision = "1"
    dimension = 256

    def __init__(self, max_tokens: int = 40) -> None:
        self.max_tokens = max_tokens

    def offsets(self, text: str) -> list[tuple[int, int]]:
        return [m.span() for m in re.finditer(r"\w+|[^\w\s]", text)]

    def _vector(self, text: str) -> np.ndarray:
        vector = np.full(self.dimension, 1e-3, dtype=np.float32)
        for word in re.findall(r"\w+", text.lower()):
            word = SYNONYMS.get(word, word)
            if len(word) > 2:
                digest = hashlib.md5(word.encode()).digest()
                vector[int.from_bytes(digest[:4], "big") % self.dimension] += 1
        return vector / np.linalg.norm(vector)

    def embed_documents(self, texts: Sequence[str]) -> np.ndarray:
        for text in texts:
            if len(self.offsets(text)) > self.max_tokens:
                raise TextTooLong(text)
        if not texts:
            return np.empty((0, self.dimension), dtype=np.float32)
        return np.stack([self._vector(t) for t in texts])

    def embed_query(self, text: str) -> np.ndarray:
        return self._vector(text)


class FakeReranker:
    """Scores by the share of query words present. Records its calls."""

    name = "fake"

    def __init__(self) -> None:
        self.calls: list[tuple[str, list[str]]] = []

    def score(self, query: str, texts: Sequence[str]) -> list[float]:
        self.calls.append((query, list(texts)))
        wanted = set(re.findall(r"\w+", query.lower()))
        return [
            10 * len(wanted & set(re.findall(r"\w+", t.lower()))) / max(1, len(wanted)) - 5
            for t in texts
        ]


class FakeLLM:
    """Returns prepared replies in order. A reply may be a function of the messages."""

    def __init__(self, *replies) -> None:
        self.replies = list(replies)
        self.prompts: list[list[dict]] = []

    def complete(self, messages, schema, max_tokens):
        self.prompts.append(list(messages))
        reply = self.replies.pop(0)
        if callable(reply):
            reply = reply(messages)
        if isinstance(reply, Exception):
            raise reply
        text = reply if isinstance(reply, str) else json.dumps(reply)
        return Completion(text, "fake-model", 100, 20, 5.0)


def sources_in(messages) -> dict[str, tuple[str, str]]:
    """Label → (video title, text) of the sources shown in a prompt."""
    found = re.findall(
        r'<source id="(S\d+)" video="(.*?)">\n(.*?)\n</source>', messages[1]["content"], re.S
    )
    return {label: (title, text) for label, title, text in found}


def make_video(video_id: int, texts: Sequence[str], first_chunk_id: int, step: float = 10.0):
    """An in-memory video with one passage per text, `step` seconds apart."""
    model = FakeEmbedder()
    document = TranscriptDocument([Segment(t, i * step, step) for i, t in enumerate(texts)])
    passages, cursor = [], 0
    for i, text in enumerate(texts):
        span = Span(cursor, cursor + len(text))
        start, end = document.time_range(span)
        passages.append(
            Passage(
                first_chunk_id + i, video_id, text, start, end, len(text.split()), document, span
            )
        )
        cursor += len(text) + 1
    index = VectorIndex(model.dimension)
    index.add([1000 + p.chunk_id for p in passages], model.embed_documents(texts))
    return VideoIndex(
        video_id, passages, index, {1000 + p.chunk_id: i for i, p in enumerate(passages)}
    )
