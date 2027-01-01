import logging
import threading
from collections.abc import Sequence
from functools import cached_property, lru_cache
from typing import Any, Protocol

log = logging.getLogger(__name__)


class Reranker(Protocol):
    name: str

    def score(self, query: str, texts: Sequence[str]) -> list[float]:
        """Relevance of each text to the query. Higher is better."""


class CrossEncoderReranker:
    """Reads the query and passage together. Loads its model on first use."""

    def __init__(self, name: str) -> None:
        self.name = name
        self._lock = threading.Lock()

    @cached_property
    def _model(self) -> Any:
        with self._lock:
            from sentence_transformers import CrossEncoder

            return CrossEncoder(self.name, device="cpu")

    def score(self, query: str, texts: Sequence[str]) -> list[float]:
        if not texts:
            return []
        pairs = [(query, text) for text in texts]
        encoded = self._model.tokenizer(
            [query] * len(texts), list(texts), truncation=False, verbose=False
        )
        if longest := max(len(ids) for ids in encoded["input_ids"]):
            limit = self._model.max_seq_length
            if longest > limit:
                log.warning("reranker truncates %d tokens to %d", longest, limit)
        return [float(s) for s in self._model.predict(pairs, show_progress_bar=False)]


@lru_cache
def get_reranker(name: str) -> CrossEncoderReranker:
    return CrossEncoderReranker(name)
