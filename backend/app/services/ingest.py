"""The ingestion job: transcript, then chunks, embeddings, and index."""

import logging
from collections.abc import Callable
from typing import Any

from app.config import get_settings
from app.database.models import Video
from app.database.session import session_scope
from app.errors import AppError
from app.ingestion.autofetch import fetch_transcript
from app.ingestion.captions import validate
from app.services.indexing import build_active_index
from app.services.transcripts import active_transcript, save_transcript

log = logging.getLogger(__name__)
Report = Callable[[str, float], None]


def _ensure_transcript(video_id: int) -> int:
    """Return the active transcript's ID, fetching one if that is allowed."""
    settings = get_settings()
    with session_scope() as session:
        video = session.get(Video, video_id)
        if video is None:
            raise AppError("video_deleted", "The video was removed.")
        video.status = "processing"
        youtube_id = video.youtube_id
        if transcript := active_transcript(session, video_id):
            return transcript.id
    if not settings.transcript_autofetch_enabled:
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
        transcript_id = _ensure_transcript(video_id)
        build_active_index(video_id, transcript_id, report)
        with session_scope() as session:
            video = session.get(Video, video_id, with_for_update=True)
            if video is None:
                return
            latest = active_transcript(session, video_id)
            # Go again if a new transcript was uploaded while this one was being indexed.
            if latest is None or latest.id == transcript_id:
                video.status = "ready"
                return


def on_failure(payload: dict[str, Any], code: str, message: str) -> None:
    """Show the failure on the video. Without a transcript, ask the user for one."""
    with session_scope() as session:
        video = session.get(Video, payload["video_id"])
        if video is None:
            return
        has_transcript = active_transcript(session, video.id) is not None
        video.status = "failed" if has_transcript else "needs_transcript"
        video.error_code, video.error_message = code, message
