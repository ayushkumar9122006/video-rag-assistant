"""Load indexes from storage and search them."""

import threading
from collections import OrderedDict
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.models import Chunk, ChunkSet, ChunkVector, EmbeddingSet, User, Video
from app.errors import AppError
from app.preprocessing.document import Span, TranscriptDocument
from app.retrieval.engine import retrieve
from app.retrieval.faiss_index import IndexCorrupt, VectorIndex
from app.retrieval.reranker import Reranker, get_reranker
from app.retrieval.search import KeywordIndex
from app.retrieval.types import Passage, RetrievalConfig, RetrievalResult, VideoIndex
from app.services import indexing
from app.services.transcripts import load_segments


class _Cache[K, V]:
    """A small thread-safe LRU cache. Keys contain set IDs, so entries never go stale."""

    def __init__(self, size: int) -> None:
        self._items: OrderedDict[K, V] = OrderedDict()
        self._size = size
        self._lock = threading.Lock()

    def get(self, key: K) -> V | None:
        with self._lock:
            if key in self._items:
                self._items.move_to_end(key)
            return self._items.get(key)

    def put(self, key: K, value: V) -> V:
        with self._lock:
            self._items[key] = value
            while len(self._items) > self._size:
                self._items.popitem(last=False)
        return value

    def clear(self) -> None:
        with self._lock:
            self._items.clear()


_videos: _Cache[tuple[int, str], VideoIndex] = _Cache(128)
_keywords: _Cache[tuple[tuple[int, str], ...], KeywordIndex] = _Cache(32)


def reranker() -> Reranker:
    return get_reranker(get_settings().reranker_model)


def warm_models() -> None:
    """Load the models before the first question, which would otherwise wait for them."""
    indexing.embedder().embed_query("warm up")
    reranker().score("warm up", ["warm up"])


def current_retrieval_config(user: User, **overrides: object) -> RetrievalConfig:
    given = {k: v for k, v in overrides.items() if v is not None}
    return RetrievalConfig.model_validate(user.preferences.get("retrieval", {}) | given)


def _load(session: Session, embedding_set: EmbeddingSet) -> VideoIndex:
    if embedding_set.checksum is None:
        raise IndexCorrupt("the index was never built")
    vectors = VectorIndex.load(indexing.index_file(embedding_set), embedding_set.checksum)
    chunk_set = session.get_one(ChunkSet, embedding_set.chunk_set_id)
    document = TranscriptDocument(load_segments(session, chunk_set.transcript_id))
    chunks = session.scalars(
        select(Chunk).where(Chunk.chunk_set_id == chunk_set.id).order_by(Chunk.idx)
    ).all()
    passages = []
    for c in chunks:
        if document.text[c.char_start : c.char_end] != c.text:
            raise IndexCorrupt("chunks were built by a different version of the app")
        passages.append(
            Passage(
                c.id,
                embedding_set.video_id,
                c.text,
                c.start_s,
                c.end_s,
                c.token_count,
                document,
                Span(c.char_start, c.char_end),
            )
        )
    position = {c.id: i for i, c in enumerate(chunks)}
    owners = {
        vector_id: position[chunk_id]
        for vector_id, chunk_id in session.execute(
            select(ChunkVector.id, ChunkVector.chunk_id).where(
                ChunkVector.embedding_set_id == embedding_set.id
            )
        )
    }
    if set(owners) != set(vectors.ids()):
        raise IndexCorrupt("the index does not match the database")
    return VideoIndex(embedding_set.video_id, passages, vectors, owners)


def load_indexes(
    session: Session, video_ids: Sequence[int]
) -> tuple[list[VideoIndex], tuple[tuple[int, str], ...]]:
    sets = session.scalars(
        select(EmbeddingSet)
        .where(EmbeddingSet.video_id.in_(video_ids), EmbeddingSet.is_active)
        .order_by(EmbeddingSet.video_id)
    ).all()
    missing = set(video_ids) - {s.video_id for s in sets}
    if missing:
        titles = session.scalars(select(Video.title).where(Video.id.in_(missing))).all()
        raise AppError("not_ready", f"Not ready to search yet: {', '.join(titles)}", 409)
    model = indexing.embedder()
    videos, key = [], []
    for s in sets:
        if s.model != model.name:
            raise AppError(
                "reindex_needed", "The embedding model changed. Process these videos again.", 409
            )
        set_key = (s.id, s.checksum or "")
        try:
            videos.append(_videos.get(set_key) or _videos.put(set_key, _load(session, s)))
        except IndexCorrupt:
            raise AppError(
                "index_damaged", "A search index is damaged. Process the video again.", 409
            ) from None
        key.append(set_key)
    return videos, tuple(key)


def search_videos(
    session: Session, video_ids: Sequence[int], query: str, config: RetrievalConfig
) -> RetrievalResult:
    """Search exactly the given videos."""
    videos, key = load_indexes(session, video_ids)
    session.commit()  # release the connection while the models run
    return retrieve(
        videos,
        query,
        config,
        embedder=indexing.embedder(),
        reranker=reranker(),
        keywords=lambda: _keywords.get(key) or _keywords.put(key, KeywordIndex(videos)),
    )
