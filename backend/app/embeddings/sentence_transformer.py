import threading
from collections.abc import Sequence
from functools import cached_property, lru_cache
from typing import Any

import numpy as np

from app.embeddings.base import TextTooLong, Vectors, check_vectors

# Some models expect an instruction before queries, but not before documents.
QUERY_PREFIX = {
    "BAAI/bge-small-en-v1.5": "Represent this sentence for searching relevant passages: ",
}


class SentenceTransformerEmbedder:
    """Loads its model on first use."""

    def __init__(self, name: str, batch_size: int = 32, truncate: bool = False) -> None:
        self.name = name
        self.batch_size = batch_size
        self.truncate = truncate  # only for measuring the damage in experiment E2
        self._lock = threading.Lock()

    @cached_property
    def _model(self) -> Any:
        with self._lock:
            from sentence_transformers import SentenceTransformer

            return SentenceTransformer(self.name, device="cpu")

    @property
    def revision(self) -> str:
        return self._model.model_card_data.base_model_revision or "unknown"

    @property
    def dimension(self) -> int:
        return self._model.get_embedding_dimension()

    @property
    def max_tokens(self) -> int:
        special = len(self._model.tokenizer("", truncation=False)["input_ids"])
        return self._model.max_seq_length - special

    def offsets(self, text: str) -> list[tuple[int, int]]:
        encoded = self._model.tokenizer(
            text,
            add_special_tokens=False,
            return_offsets_mapping=True,
            truncation=False,
            verbose=False,
        )
        return [(a, b) for a, b in encoded["offset_mapping"] if b > a]

    def _encode(self, texts: Sequence[str]) -> Vectors:
        vectors = self._model.encode(
            list(texts),
            batch_size=self.batch_size,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        rows = np.asarray(vectors, dtype=np.float32).reshape(len(texts), -1)
        return check_vectors(rows, len(texts), self.dimension) if len(texts) else rows

    def embed_documents(self, texts: Sequence[str]) -> Vectors:
        if not texts:
            return np.empty((0, self.dimension), dtype=np.float32)
        if not self.truncate:
            for text in texts:
                if (count := len(self.offsets(text))) > self.max_tokens:
                    raise TextTooLong(f"{count} tokens exceeds {self.max_tokens} for {self.name}")
        return self._encode(texts)

    def embed_query(self, text: str) -> Vectors:
        return self._encode([QUERY_PREFIX.get(self.name, "") + text])[0]


@lru_cache
def get_embedder(name: str, batch_size: int = 32) -> SentenceTransformerEmbedder:
    return SentenceTransformerEmbedder(name, batch_size)
