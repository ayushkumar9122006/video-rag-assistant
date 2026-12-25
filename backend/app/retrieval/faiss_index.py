"""An exact cosine index for one video, keyed by database IDs."""

import hashlib
import os
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import faiss
import numpy as np

from app.embeddings.base import Vectors, check_vectors


class IndexCorrupt(Exception):
    pass


class VectorIndex:
    def __init__(self, dimension: int) -> None:
        self._index: Any = faiss.IndexIDMap2(faiss.IndexFlatIP(dimension))

    @property
    def dimension(self) -> int:
        return self._index.d

    def __len__(self) -> int:
        return self._index.ntotal

    def ids(self) -> list[int]:
        return faiss.vector_to_array(self._index.id_map).tolist()

    def add(self, ids: Sequence[int], vectors: Vectors) -> None:
        check_vectors(vectors, len(ids), self.dimension)
        if len(set(ids)) != len(ids) or set(ids) & set(self.ids()):
            raise ValueError("duplicate vector IDs")
        if ids:
            self._index.add_with_ids(np.ascontiguousarray(vectors), np.array(ids, dtype=np.int64))

    def remove(self, ids: Sequence[int]) -> int:
        return self._index.remove_ids(faiss.IDSelectorBatch(np.array(ids, dtype=np.int64)))

    def search(self, query: Vectors, k: int) -> list[tuple[int, float]]:
        """The k most similar (ID, cosine) pairs, best first."""
        k = min(k, len(self))
        if k <= 0:
            return []
        scores, ids = self._index.search(check_vectors(query.reshape(1, -1), 1, self.dimension), k)
        return [(int(i), float(s)) for i, s in zip(ids[0], scores[0], strict=True) if i != -1]

    def save(self, path: Path) -> str:
        """Write atomically and return a checksum. A reader never sees a partial file."""
        data = faiss.serialize_index(self._index).tobytes()
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
        try:
            with os.fdopen(fd, "wb") as file:
                file.write(data)
                file.flush()
                os.fsync(file.fileno())
            os.replace(temporary, path)
        except BaseException:
            Path(temporary).unlink(missing_ok=True)
            raise
        return hashlib.sha256(data).hexdigest()

    @classmethod
    def load(cls, path: Path, checksum: str) -> "VectorIndex":
        try:
            data = path.read_bytes()
        except OSError as exc:
            raise IndexCorrupt(f"cannot read {path.name}") from exc
        if hashlib.sha256(data).hexdigest() != checksum:
            raise IndexCorrupt(f"checksum mismatch for {path.name}")
        result = cls.__new__(cls)
        result._index = faiss.deserialize_index(np.frombuffer(data, dtype=np.uint8))
        return result
