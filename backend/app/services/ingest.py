"""The ingestion job: transcript, then chunks, embeddings, and index."""

import logging
from collections.abc import Callable
from typing import Any

from app.config import get_settings
from app.database.models import Video
from app.database.session import session_scope
from app.errors import AppError
from app.ingestion import gemini
from app.ingestion.autofetch import fetch_transcript
from app.ingestion.captions import validate
from app.services import media
from app.services.indexing import build_active_index
from app.services.transcripts import active_transcript, save_transcript

log = logging.getLogger(__name__)
Report = Callable[[str, float], None]


def _transcribe(video_id: int, youtube_id: str, translate: bool, report: Report) -> int:
    """Have Gemini write down the uploaded file, or the YouTube video."""
    settings = get_settings()

    def progress(done: float) -> None:
        report("transcribing", 0.05 + 0.5 * done)

    report("transcribing", 0.05)
    path = media.recording(video_id)
    if path is not None:
        result = gemini.from_file(
            path, media.TYPES[path.suffix], translate=translate, progress=progress
        )
    elif not media.is_upload(youtube_id):
        result = gemini.from_youtube(youtube_id, translate=translate, progress=progress)
    else:
        raise AppError("needs_transcript", "Upload the file again.")
    segments = validate(result.segments, settings.max_segments)
    with session_scope() as session:
        video = session.get(Video, video_id)
        if video is None:
            raise AppError("video_deleted", "The video was removed.")
        transcript = save_transcript(
            session,
            video,
            segments,
            source="ai",
            language=result.language,
            is_generated=True,
        )
        keep = media.is_upload(video.youtube_id)
        transcript_id = transcript.id
    media.finished(video_id, keep_recording=keep)
    return transcript_id


def _ensure_transcript(video_id: int, report: Report) -> int:
    """Return the active transcript's ID, fetching one if that is allowed."""
    settings = get_settings()
    with session_scope() as session:
        video = session.get(Video, video_id)
        if video is None:
            raise AppError("video_deleted", "The video was removed.")
        video.status = "processing"
        youtube_id = video.youtube_id
        request = media.pending(video_id)
        if request is None and (transcript := active_transcript(session, video_id)):
            return transcript.id
    if request is not None:
        return _transcribe(video_id, youtube_id, request["translate"], report)
    if not settings.transcript_autofetch_enabled or media.is_upload(youtube_id):
        raise AppError("needs_transcript", "Upload a transcript for this video.")
    fetched = fetch_transcript(youtube_id, settings.transcript_languages)
    segments = validate(fetched.segments, settings.max_segments)
    with session_scope() as session:
        return save_transcript(
            session,
            session.get_one(Video, video_id),
            segments,
            source="autofetch",
            language=fetched.language,
            is_generated=fetched.is_generated,
        ).id


def run(payload: dict[str, Any], report: Report) -> None:
    video_id = payload["video_id"]
    while True:
        report("transcript", 0.05)
        transcript_id = _ensure_transcript(video_id, report)
        build_active_index(video_id, transcript_id, report)
        with session_scope() as session:
            video = session.get(Video, video_id, with_for_update=True)
            if video is None:
                return
            latest = active_transcript(session, video_id)
            # Go again if a new transcript was uploaded while this one was being indexed.
            # The same goes for a file or transcription asked for in the meantime.
            if media.pending(video_id) is None and (latest is None or latest.id == transcript_id):
                video.status = "ready"
                return


def on_failure(payload: dict[str, Any], code: str, message: str) -> None:
    """Show the failure on the video. Without a transcript, ask the user for one."""
    with session_scope() as session:
        video = session.get(Video, payload["video_id"])
        if video is None:
            return
        has_transcript = (
            active_transcript(session, video.id) is not None
            or media.pending(video.id) is not None  # the request is kept, so it can be retried
        )
        video.status = "failed" if has_transcript else "needs_transcript"
        video.error_code, video.error_message = code, message
