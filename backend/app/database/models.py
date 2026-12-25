"""ORM models. See DATABASE_SCHEMA.md for the reasoning behind each table."""

from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Index, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, one_of

VIDEO_STATUSES = ("needs_transcript", "queued", "processing", "ready", "failed")
TRANSCRIPT_SOURCES = ("upload", "autofetch")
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
