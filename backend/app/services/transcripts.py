"""Store and read transcripts."""

import hashlib
import json
from collections.abc import Sequence

from sqlalchemy import insert, select, update
from sqlalchemy.orm import Session

from app.database.models import Transcript, TranscriptSegment, Video
from app.preprocessing.types import Segment


def content_hash(segments: Sequence[Segment]) -> str:
    rows = [[s.text, s.start, s.duration] for s in segments]
    return hashlib.sha256(json.dumps(rows, ensure_ascii=False).encode()).hexdigest()


def save_transcript(
    session: Session,
    video: Video,
    segments: Sequence[Segment],
    *,
    source: str,
    language: str,
    is_generated: bool | None = None,
) -> Transcript:
    """Store segments and make them the active transcript. Identical content is reused."""
    digest = content_hash(segments)
    session.execute(
        update(Transcript).where(Transcript.video_id == video.id).values(is_active=False)
    )
    transcript = session.scalars(
        select(Transcript).where(Transcript.video_id == video.id, Transcript.content_hash == digest)
    ).first()
    if transcript is None:
        transcript = Transcript(
            video_id=video.id,
            source=source,
            language=language,
            is_generated=is_generated,
            content_hash=digest,
            is_active=True,
        )
        session.add(transcript)
        session.flush()
        session.execute(
            insert(TranscriptSegment),
            [
                {
                    "transcript_id": transcript.id,
                    "idx": i,
                    "text": s.text,
                    "start_s": s.start,
                    "duration_s": s.duration,
                }
                for i, s in enumerate(segments)
            ],
        )
    transcript.is_active = True
    video.duration_s = max(s.end for s in segments)
    session.flush()
    return transcript


def active_transcript(session: Session, video_id: int) -> Transcript | None:
    return session.scalars(
        select(Transcript).where(Transcript.video_id == video_id, Transcript.is_active)
    ).first()


def load_segments(session: Session, transcript_id: int) -> list[Segment]:
    rows = session.execute(
        select(TranscriptSegment.text, TranscriptSegment.start_s, TranscriptSegment.duration_s)
        .where(TranscriptSegment.transcript_id == transcript_id)
        .order_by(TranscriptSegment.idx)
    )
    return [Segment(*row) for row in rows]
