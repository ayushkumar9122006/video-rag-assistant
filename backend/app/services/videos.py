"""Library use cases: add, list, and remove videos."""

import shutil
from collections.abc import Sequence
from pathlib import PurePosixPath

from sqlalchemy import delete, exists, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.models import Job, LibraryItem, Video
from app.errors import AppError, NotFound
from app.ingestion import gemini, remote
from app.ingestion.captions import parse_transcript
from app.ingestion.youtube import fetch_metadata, parse_video_id
from app.jobs import queue
from app.services import media
from app.services.transcripts import active_transcript, save_transcript


def get_video(session: Session, user_id: int, video_id: int) -> Video:
    video = session.scalars(
        select(Video)
        .join(LibraryItem, LibraryItem.video_id == Video.id)
        .where(Video.id == video_id, LibraryItem.user_id == user_id)
    ).first()
    if video is None:
        raise NotFound("Video")
    return video


def list_videos(session: Session, user_id: int) -> Sequence[Video]:
    return session.scalars(
        select(Video)
        .join(LibraryItem, LibraryItem.video_id == Video.id)
        .where(LibraryItem.user_id == user_id)
        .order_by(LibraryItem.id.desc())
    ).all()


def queue_ingestion(session: Session, video: Video) -> Job:
    video.status = "queued"
    video.error_code = video.error_message = None
    return queue.enqueue(session, "ingest", {"video_id": video.id}, f"ingest:{video.id}")


def add_video(session: Session, user_id: int, url: str, title: str | None) -> tuple[Video, bool]:
    """Add a video to the library. Returns the video and whether it is new to the app."""
    youtube_id = parse_video_id(url)
    video = session.scalars(select(Video).where(Video.youtube_id == youtube_id)).first()
    created = False
    if video is None:
        metadata = fetch_metadata(youtube_id)
        # Two simultaneous requests may both get here; the unique key picks one.
        new_id = session.scalar(
            insert(Video)
            .values(
                youtube_id=youtube_id,
                title=title or (metadata.title if metadata else f"YouTube video {youtube_id}"),
                channel=metadata.channel if metadata else None,
                thumbnail_url=metadata.thumbnail_url if metadata else None,
                status="needs_transcript",
            )
            .on_conflict_do_nothing()
            .returning(Video.id)
        )
        created = new_id is not None
        video = session.scalars(select(Video).where(Video.youtube_id == youtube_id)).one()
    session.execute(
        insert(LibraryItem).values(user_id=user_id, video_id=video.id).on_conflict_do_nothing()
    )
    if get_settings().transcript_autofetch_enabled and video.status == "needs_transcript":
        queue_ingestion(session, video)
    return video, created


def upload_transcript(session: Session, video: Video, raw: bytes, language: str) -> Job:
    settings = get_settings()
    if len(raw) > settings.max_upload_bytes:
        raise AppError("file_too_large", "The transcript file is too large.", 413)
    segments = parse_transcript(raw, settings.max_segments)
    save_transcript(session, video, segments, source="upload", language=language)
    # A caption file given now replaces a transcription that has not happened yet.
    if media.pending(video.id) is not None:
        media.finished(video.id, keep_recording=media.is_upload(video.youtube_id))
    return queue_ingestion(session, video)


def upload_recording(
    session: Session, video: Video, received: media.Received, *, translate: bool
) -> Job:
    gemini.api_key()  # fail now if no key is set, not later in the worker
    media.store(video.id, received, translate=translate)
    return queue_ingestion(session, video)


def transcribe_youtube(session: Session, video: Video, *, translate: bool) -> Job:
    if media.is_upload(video.youtube_id):
        raise AppError("not_youtube", "Upload the file again to transcribe it.", 409)
    gemini.api_key()
    media.request(video.id, translate=translate)
    return queue_ingestion(session, video)


def add_link(
    session: Session, user_id: int, url: str, title: str | None, *, translate: bool
) -> tuple[Video, bool]:
    """Add a file from a direct link on another site."""
    gemini.api_key()
    for name, blocks in remote.fetch(url, media.TYPES):
        received = media.receive(blocks, name)
        try:
            return add_recording(session, user_id, received, name, title, translate=translate)
        finally:
            received.path.unlink(missing_ok=True)
    raise AppError("link_refused", "The file could not be downloaded.", 422)


def add_recording(
    session: Session,
    user_id: int,
    received: media.Received,
    filename: str,
    title: str | None,
    *,
    translate: bool,
) -> tuple[Video, bool]:
    """Add a recording that has no YouTube link. The same file is one video."""
    key = received.upload_key
    # Browsers may send a Windows path.
    name = PurePosixPath(filename.replace("\\", "/")).stem.strip()
    new_id = session.scalar(
        insert(Video)
        .values(youtube_id=key, title=title or name[:300] or "Recording", status="needs_transcript")
        .on_conflict_do_nothing()
        .returning(Video.id)
    )
    video = session.scalars(select(Video).where(Video.youtube_id == key)).one()
    session.execute(
        insert(LibraryItem).values(user_id=user_id, video_id=video.id).on_conflict_do_nothing()
    )
    upload_recording(session, video, received, translate=translate)
    return video, new_id is not None


def recording_for(session: Session, user_id: int, key: str) -> tuple[Video, str]:
    """The stored file of an uploaded recording in this user's library, and its type."""
    video = session.scalars(
        select(Video)
        .join(LibraryItem, LibraryItem.video_id == Video.id)
        .where(Video.youtube_id == key, LibraryItem.user_id == user_id)
    ).first()
    path = media.recording(video.id) if video and media.is_upload(key) else None
    if video is None or path is None:
        raise NotFound("Recording")
    return video, str(path)


def retry_ingestion(session: Session, video: Video) -> Job:
    if (
        active_transcript(session, video.id) is None
        and media.pending(video.id) is None
        and (media.is_upload(video.youtube_id) or not get_settings().transcript_autofetch_enabled)
    ):
        raise AppError("needs_transcript", "Upload a transcript for this video first.", 409)
    return queue_ingestion(session, video)


def remove_video(session: Session, user_id: int, video_id: int) -> None:
    """Remove from the library, and delete the video once nobody has it."""
    video = get_video(session, user_id, video_id)
    session.execute(
        delete(LibraryItem).where(LibraryItem.user_id == user_id, LibraryItem.video_id == video.id)
    )
    if not session.scalar(select(exists().where(LibraryItem.video_id == video.id))):
        session.delete(video)
        session.flush()
        # The rows are gone, so nothing can open these files any more.
        shutil.rmtree(get_settings().data_dir / "indexes" / str(video_id), ignore_errors=True)
        media.remove(video_id)
