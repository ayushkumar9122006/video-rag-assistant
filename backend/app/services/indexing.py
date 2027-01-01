"""Build, store, and activate the search index of a video."""

import hashlib
import json
import logging
from collections.abc import Callable
from pathlib import Path

import numpy as np
from sqlalchemy import insert, select, update
from sqlalchemy.orm import Session

from app.chunking.chunkers import ChunkConfig, chunk_document, covers
from app.config import get_settings
from app.database.models import Chunk, ChunkSet, ChunkVector, EmbeddingSet, Transcript, User
from app.database.session import session_scope
from app.embeddings.base import Embedder, windows
from app.embeddings.sentence_transformer import get_embedder
from app.errors import AppError
from app.preprocessing.document import PREPROCESS_VERSION, TranscriptDocument
from app.preprocessing.text import topics
from app.retrieval.faiss_index import IndexCorrupt, VectorIndex
from app.services.transcripts import load_segments

log = logging.getLogger(__name__)


def embedder() -> Embedder:
    settings = get_settings()
    return get_embedder(settings.embedding_model, settings.embedding_batch_size)


def config_hash(**parts: object) -> str:
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()[:32]


def current_chunk_config(session: Session) -> ChunkConfig:
    """Saved preferences over environment defaults."""
    settings = get_settings()
    base = {
        "strategy": settings.chunk_strategy,
        "size": settings.chunk_size,
        "overlap": settings.chunk_overlap,
    }
    preferences = session.scalars(select(User.preferences).order_by(User.id).limit(1)).one()
    return ChunkConfig.model_validate(base | preferences.get("chunking", {}))


def index_file(embedding_set: EmbeddingSet) -> Path:
    if embedding_set.index_path is None:
        raise IndexCorrupt("the index was never built")
    return get_settings().data_dir / embedding_set.index_path


def ensure_chunks(
    session: Session, transcript_id: int, config: ChunkConfig, model: Embedder
) -> int:
    """Return the chunk set for this configuration, creating it if needed."""
    digest = config_hash(
        chunking=config.model_dump(),
        preprocess=PREPROCESS_VERSION,
        tokenizer=model.name,
        revision=model.revision,
    )
    existing = session.scalar(
        select(ChunkSet.id).where(
            ChunkSet.transcript_id == transcript_id, ChunkSet.config_hash == digest
        )
    )
    if existing:
        return existing
    document = TranscriptDocument(load_segments(session, transcript_id))
    spans = chunk_document(document, config, model, model)
    if not spans:
        raise AppError("empty_transcript", "The transcript contains no speech.")
    if not covers(document, spans):
        raise RuntimeError("chunking lost part of the transcript")
    chunk_set = ChunkSet(
        transcript_id=transcript_id,
        strategy=config.strategy,
        params=config.model_dump(),
        config_hash=digest,
    )
    session.add(chunk_set)
    session.flush()
    texts = [document.text[s.start : s.end] for s in spans]
    rows = []
    for i, (span, text, topic) in enumerate(zip(spans, texts, topics(texts), strict=True)):
        first, last = document.segment_range(span)
        start, end = document.time_range(span)
        rows.append(
            {
                "chunk_set_id": chunk_set.id,
                "idx": i,
                "text": text,
                "topic": topic,
                "token_count": len(model.offsets(text)),
                "char_start": span.start,
                "char_end": span.end,
                "first_segment_idx": first,
                "last_segment_idx": last,
                "start_s": start,
                "end_s": end,
            }
        )
    session.execute(insert(Chunk), rows)
    return chunk_set.id


def _is_usable(embedding_set: EmbeddingSet) -> bool:
    if embedding_set.checksum is None:
        return False
    try:
        VectorIndex.load(index_file(embedding_set), embedding_set.checksum)
    except IndexCorrupt:
        return False
    return True


def ensure_index(
    video_id: int, chunk_set_id: int, model: Embedder, progress: Callable[[float], None]
) -> int:
    """Embed a chunk set and write its index. Reuses an intact index with the same settings."""
    overlap = model.max_tokens // 5
    params = {"window": model.max_tokens, "window_overlap": overlap}
    digest = config_hash(model=model.name, revision=model.revision, **params)
    with session_scope() as session:
        current = session.scalars(
            select(EmbeddingSet).where(
                EmbeddingSet.chunk_set_id == chunk_set_id, EmbeddingSet.config_hash == digest
            )
        ).first()
        if current and _is_usable(current):
            return current.id
        chunks = session.execute(
            select(Chunk.id, Chunk.text)
            .where(Chunk.chunk_set_id == chunk_set_id)
            .order_by(Chunk.idx)
        ).all()

    pieces = [
        (chunk_id, i, text)
        for chunk_id, full in chunks
        for i, text in enumerate(windows(model, full, model.max_tokens, overlap))
    ]
    batch = get_settings().embedding_batch_size
    vectors = []
    for i in range(0, len(pieces), batch):
        vectors.append(model.embed_documents([p[2] for p in pieces[i : i + batch]]))
        progress(min(1.0, (i + batch) / len(pieces)))

    with session_scope() as session:
        if current:  # a damaged or unfinished set: rebuild from scratch
            session.delete(session.get_one(EmbeddingSet, current.id))
            session.flush()
        embedding_set = EmbeddingSet(
            chunk_set_id=chunk_set_id,
            video_id=video_id,
            model=model.name,
            model_revision=model.revision,
            dimension=model.dimension,
            params=params,
            config_hash=digest,
        )
        session.add(embedding_set)
        session.flush()
        ids = session.scalars(
            insert(ChunkVector).returning(ChunkVector.id, sort_by_parameter_order=True),
            [
                {"embedding_set_id": embedding_set.id, "chunk_id": c, "window_idx": w}
                for c, w, _ in pieces
            ],
        ).all()
        index = VectorIndex(model.dimension)
        index.add(list(ids), np.concatenate(vectors))
        relative = f"indexes/{video_id}/{embedding_set.id}.faiss"
        embedding_set.checksum = index.save(get_settings().data_dir / relative)
        embedding_set.index_path = relative
        return embedding_set.id


def activate(session: Session, video_id: int, embedding_set_id: int) -> None:
    session.execute(
        update(EmbeddingSet)
        .where(EmbeddingSet.video_id == video_id, EmbeddingSet.is_active)
        .values(is_active=False)
    )
    session.execute(
        update(EmbeddingSet).where(EmbeddingSet.id == embedding_set_id).values(is_active=True)
    )


def build_active_index(
    video_id: int, transcript_id: int, report: Callable[[str, float], None]
) -> None:
    model = embedder()
    report("chunking", 0.15)
    with session_scope() as session:
        if session.get(Transcript, transcript_id) is None:
            raise AppError("video_deleted", "The video was removed.")
        chunk_set_id = ensure_chunks(session, transcript_id, current_chunk_config(session), model)
    report("embedding", 0.3)
    embedding_set_id = ensure_index(
        video_id, chunk_set_id, model, lambda p: report("embedding", 0.3 + 0.6 * p)
    )
    report("indexing", 0.95)
    with session_scope() as session:
        activate(session, video_id, embedding_set_id)
