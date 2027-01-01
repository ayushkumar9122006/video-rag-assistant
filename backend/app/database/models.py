"""ORM models. See DATABASE_SCHEMA.md for the reasoning behind each table."""

from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Index, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, one_of

VIDEO_STATUSES = ("needs_transcript", "queued", "processing", "ready", "failed")
TRANSCRIPT_SOURCES = ("upload", "autofetch", "speech")
JOB_STATUSES = ("queued", "running", "succeeded", "failed")


def fk(target: str, *, ondelete: str = "CASCADE", index: bool = True, **kw):
    return mapped_column(BigInteger, ForeignKey(target, ondelete=ondelete), index=index, **kw)


class User(Base):
    __tablename__ = "users"
    display_name: Mapped[str]
    preferences: Mapped[dict] = mapped_column(server_default=text("'{}'"), default=dict)


class Video(Base):
    __tablename__ = "videos"
    __table_args__ = (one_of("status", VIDEO_STATUSES),)
    youtube_id: Mapped[str] = mapped_column(unique=True)
    title: Mapped[str]
    channel: Mapped[str | None]
    duration_s: Mapped[float | None]
    thumbnail_url: Mapped[str | None]
    status: Mapped[str]
    error_code: Mapped[str | None]
    error_message: Mapped[str | None] = mapped_column(Text)


class LibraryItem(Base):
    __tablename__ = "library_items"
    __table_args__ = (UniqueConstraint("user_id", "video_id"),)
    user_id: Mapped[int] = fk("users.id", index=False)
    video_id: Mapped[int] = fk("videos.id")
    video: Mapped[Video] = relationship()


class Transcript(Base):
    __tablename__ = "transcripts"
    __table_args__ = (
        one_of("source", TRANSCRIPT_SOURCES),
        UniqueConstraint("video_id", "content_hash"),
        Index(
            "uq_transcripts_active",
            "video_id",
            unique=True,
            postgresql_where=text("is_active"),
        ),
    )
    video_id: Mapped[int] = fk("videos.id")
    source: Mapped[str]
    language: Mapped[str]
    is_generated: Mapped[bool | None]
    content_hash: Mapped[str]
    is_active: Mapped[bool]


class TranscriptSegment(Base):
    """Original caption text. Never modified."""

    __tablename__ = "transcript_segments"
    __table_args__ = (
        UniqueConstraint("transcript_id", "idx"),
        CheckConstraint("start_s >= 0 AND duration_s >= 0", name="times"),
    )
    transcript_id: Mapped[int] = fk("transcripts.id", index=False)
    idx: Mapped[int]
    text: Mapped[str] = mapped_column(Text)
    start_s: Mapped[float]
    duration_s: Mapped[float]


class ChunkSet(Base):
    """One way of splitting a transcript. Settings changes add a set instead of replacing one."""

    __tablename__ = "chunk_sets"
    __table_args__ = (UniqueConstraint("transcript_id", "config_hash"),)
    transcript_id: Mapped[int] = fk("transcripts.id", index=False)
    strategy: Mapped[str]
    params: Mapped[dict]
    config_hash: Mapped[str]


class Chunk(Base):
    __tablename__ = "chunks"
    __table_args__ = (
        UniqueConstraint("chunk_set_id", "idx"),
        CheckConstraint("end_s >= start_s AND char_end > char_start", name="ranges"),
    )
    chunk_set_id: Mapped[int] = fk("chunk_sets.id", index=False)
    idx: Mapped[int]
    text: Mapped[str] = mapped_column(Text)
    token_count: Mapped[int]
    char_start: Mapped[int]
    char_end: Mapped[int]
    first_segment_idx: Mapped[int]
    last_segment_idx: Mapped[int]
    start_s: Mapped[float]
    end_s: Mapped[float]
    topic: Mapped[str]


class EmbeddingSet(Base):
    """Vectors of one chunk set from one model, stored in one FAISS file."""

    __tablename__ = "embedding_sets"
    __table_args__ = (
        UniqueConstraint("chunk_set_id", "config_hash"),
        Index(
            "uq_embedding_sets_active", "video_id", unique=True, postgresql_where=text("is_active")
        ),
    )
    chunk_set_id: Mapped[int] = fk("chunk_sets.id", index=False)
    video_id: Mapped[int] = fk("videos.id")
    model: Mapped[str]
    model_revision: Mapped[str]
    dimension: Mapped[int]
    params: Mapped[dict]
    config_hash: Mapped[str]
    index_path: Mapped[str | None]
    checksum: Mapped[str | None]
    is_active: Mapped[bool] = mapped_column(default=False)


class ChunkVector(Base):
    """`id` is the FAISS ID. Long chunks have one vector per window."""

    __tablename__ = "chunk_vectors"
    __table_args__ = (UniqueConstraint("embedding_set_id", "chunk_id", "window_idx"),)
    embedding_set_id: Mapped[int] = fk("embedding_sets.id", index=False)
    chunk_id: Mapped[int] = fk("chunks.id")
    window_idx: Mapped[int]


class ChatSession(Base):
    __tablename__ = "chat_sessions"
    user_id: Mapped[int] = fk("users.id")
    title: Mapped[str]


class ChatSessionVideo(Base):
    """The videos a conversation may use."""

    __tablename__ = "chat_session_videos"
    __table_args__ = (UniqueConstraint("session_id", "video_id"),)
    session_id: Mapped[int] = fk("chat_sessions.id", index=False)
    video_id: Mapped[int] = fk("videos.id")


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (
        one_of("role", ("user", "assistant")),
        CheckConstraint(
            "outcome IS NULL OR outcome IN ('answered', 'insufficient_evidence')", name="outcome"
        ),
    )
    session_id: Mapped[int] = fk("chat_sessions.id")
    role: Mapped[str]
    content: Mapped[str] = mapped_column(Text)
    outcome: Mapped[str | None]
    not_covered: Mapped[str | None] = mapped_column(Text)
    search_query: Mapped[str | None] = mapped_column(Text)
    # How the answer was produced: settings, retrieved passages, timings, tokens, and versions.
    trace: Mapped[dict | None]
    citations: Mapped[list["MessageCitation"]] = relationship(
        order_by="MessageCitation.ordinal", cascade="all, delete-orphan"
    )


class MessageCitation(Base):
    """Copies the quote and times, so an answer stays valid after the video is re-indexed."""

    __tablename__ = "message_citations"
    __table_args__ = (UniqueConstraint("message_id", "ordinal"),)
    message_id: Mapped[int] = fk("messages.id", index=False)
    ordinal: Mapped[int]
    video_id: Mapped[int] = fk("videos.id")
    chunk_id: Mapped[int | None] = fk("chunks.id", ondelete="SET NULL")
    quote: Mapped[str] = mapped_column(Text)
    start_s: Mapped[float]
    end_s: Mapped[float]
    video: Mapped[Video] = relationship()


class Collection(Base):
    __tablename__ = "collections"
    user_id: Mapped[int] = fk("users.id")
    name: Mapped[str]
    description: Mapped[str] = mapped_column(Text, default="")


class CollectionVideo(Base):
    __tablename__ = "collection_videos"
    __table_args__ = (UniqueConstraint("collection_id", "video_id"),)
    collection_id: Mapped[int] = fk("collections.id", index=False)
    video_id: Mapped[int] = fk("videos.id")


class StudyMaterial(Base):
    """A generated summary, set of notes, comparison, or quiz."""

    __tablename__ = "study_materials"
    __table_args__ = (
        one_of("kind", ("summary", "notes", "comparison", "quiz")),
        one_of("status", ("pending", "ready", "failed")),
    )
    user_id: Mapped[int] = fk("users.id")
    kind: Mapped[str]
    title: Mapped[str]
    options: Mapped[dict]
    status: Mapped[str] = mapped_column(default="pending")
    error_message: Mapped[str | None] = mapped_column(Text)
    # Validated output. Every source in it holds a video, a quote, and times.
    content: Mapped[dict | None]
    trace: Mapped[dict | None]


class StudyMaterialVideo(Base):
    __tablename__ = "study_material_videos"
    __table_args__ = (UniqueConstraint("material_id", "video_id"),)
    material_id: Mapped[int] = fk("study_materials.id", index=False)
    video_id: Mapped[int] = fk("videos.id")


class QuizAttempt(Base):
    __tablename__ = "quiz_attempts"
    material_id: Mapped[int] = fk("study_materials.id")
    answers: Mapped[list]  # chosen option per question, or null
    score: Mapped[int]
    total: Mapped[int]


class Note(Base):
    """Written by the user, optionally about a moment in a video."""

    __tablename__ = "notes"
    user_id: Mapped[int] = fk("users.id")
    title: Mapped[str]
    body: Mapped[str] = mapped_column(Text)
    video_id: Mapped[int | None] = fk("videos.id", ondelete="SET NULL")
    start_s: Mapped[float | None]


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (
        one_of("status", JOB_STATUSES),
        Index(
            "uq_jobs_active_dedupe_key",
            "dedupe_key",
            unique=True,
            postgresql_where=text("status IN ('queued', 'running')"),
        ),
        Index("ix_jobs_claim", "status", "run_after"),
    )
    kind: Mapped[str]
    payload: Mapped[dict]
    dedupe_key: Mapped[str]
    status: Mapped[str] = mapped_column(default="queued")
    stage: Mapped[str | None]
    progress: Mapped[float] = mapped_column(default=0.0)
    attempts: Mapped[int] = mapped_column(default=0)
    max_attempts: Mapped[int] = mapped_column(default=3)
    run_after: Mapped[datetime] = mapped_column(server_default=text("now()"))
    lease_expires_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]
    error_code: Mapped[str | None]
    error_message: Mapped[str | None] = mapped_column(Text)


class WorkerHeartbeat(Base):
    __tablename__ = "worker_heartbeats"
    name: Mapped[str] = mapped_column(unique=True)
    seen_at: Mapped[datetime]
