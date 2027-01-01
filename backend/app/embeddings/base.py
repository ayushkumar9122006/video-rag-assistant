from collections.abc import Sequence
from typing import Protocol

import numpy as np
from numpy.typing import NDArray

Vectors = NDArray[np.float32]


class TextTooLong(ValueError):
    """The model would silently ignore part of this text."""


class Tokenizer(Protocol):
    def offsets(self, text: str) -> list[tuple[int, int]]:
        """Character range of every token, without truncation or special tokens."""


class Embedder(Tokenizer, Protocol):
    name: str

    @property
    def revision(self) -> str: ...

    @property
    def dimension(self) -> int: ...

    @property
    def max_tokens(self) -> int:
        """Tokens available to text, after special tokens."""

    def embed_documents(self, texts: Sequence[str]) -> Vectors:
        """One L2-normalised row per text. Raises TextTooLong instead of truncating."""

    def embed_query(self, text: str) -> Vectors:
        """One L2-normalised vector. Overlong queries are truncated."""


def windows(tokenizer: Tokenizer, text: str, size: int, overlap: int) -> list[str]:
    """Cover a text with overlapping pieces of at most `size` tokens."""
    if not 0 <= overlap < size:
        raise ValueError("overlap must be smaller than size")
    offsets = tokenizer.offsets(text)
    if len(offsets) <= size:
        return [text]
    pieces = []
    for i in range(0, len(offsets), size - overlap):
        last = min(i + size, len(offsets))
        pieces.append(text[offsets[i][0] : offsets[last - 1][1]])
        if last == len(offsets):
            break
    return pieces


def check_vectors(vectors: Vectors, rows: int, dimension: int) -> Vectors:
    if vectors.shape != (rows, dimension):
        raise ValueError(f"expected shape {(rows, dimension)}, got {vectors.shape}")
    if not np.isfinite(vectors).all():
        raise ValueError("vectors contain NaN or infinity")
    if rows and not np.allclose(np.linalg.norm(vectors, axis=1), 1.0, atol=1e-3):
        raise ValueError("vectors must be L2-normalised")
    return vectors
