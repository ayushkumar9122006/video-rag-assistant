"""Deterministic stand-ins for the models."""

import hashlib
import re
from collections.abc import Sequence

import numpy as np

from app.embeddings.base import TextTooLong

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
