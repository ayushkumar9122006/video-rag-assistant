from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, File, Form, Response, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import select

from app.api.deps import Config, CurrentUser, Db
from app.api.schemas import Orm
from app.database.models import Job, TranscriptSegment
from app.errors import AppError, NotFound
from app.services import media
from app.services import videos as service
from app.services.transcripts import active_transcript

router = APIRouter(tags=["videos"])


class VideoCreate(BaseModel):
    url: str = Field(max_length=2000)
    title: Annotated[
        str | None, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)
    ] = None


class VideoOut(Orm):
    id: int
    youtube_id: str
    title: str
    channel: str | None
    duration_s: float | None
    thumbnail_url: str | None
    status: Literal["needs_transcript", "queued", "processing", "ready", "failed"]
    error_code: str | None
    error_message: str | None
    created_at: datetime


class JobOut(Orm):
    id: int
    status: Literal["queued", "running", "succeeded", "failed"]
    stage: str | None
    progress: float
    attempts: int
    error_code: str | None
    error_message: str | None


class SegmentOut(Orm):
    idx: int
    text: str
    start_s: float
    duration_s: float


class TranscriptOut(BaseModel):
    source: str
    language: str
    is_generated: bool | None
    segments: list[SegmentOut]


@router.post("/videos", status_code=201)
def add_video(body: VideoCreate, session: Db, user: CurrentUser, response: Response) -> VideoOut:
    """Add a video. Returns 200 with the existing video if it was already added."""
    video, created = service.add_video(session, user.id, body.url, body.title)
    if not created:
        response.status_code = 200
    return VideoOut.model_validate(video)


@router.get("/videos")
def list_videos(session: Db, user: CurrentUser) -> list[VideoOut]:
    return [VideoOut.model_validate(v) for v in service.list_videos(session, user.id)]


@router.get("/videos/{video_id}")
def get_video(video_id: int, session: Db, user: CurrentUser) -> VideoOut:
    return VideoOut.model_validate(service.get_video(session, user.id, video_id))


@router.delete("/videos/{video_id}", status_code=204)
def delete_video(video_id: int, session: Db, user: CurrentUser) -> None:
    service.remove_video(session, user.id, video_id)


@router.put("/videos/{video_id}/transcript", status_code=202)
def upload_transcript(
    video_id: int,
    session: Db,
    user: CurrentUser,
    settings: Config,
    file: Annotated[UploadFile, File(description="SRT, VTT, or JSON")],
    language: Annotated[str, Form(pattern=r"^[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*$")] = "en",
) -> JobOut:
    video = service.get_video(session, user.id, video_id)
    raw = file.file.read(settings.max_upload_bytes + 1)
    return JobOut.model_validate(service.upload_transcript(session, video, raw, language))


Task = Annotated[
    Literal["transcribe", "translate"],
    Form(description="Write the words as spoken, or translated into English"),
]
Recording = Annotated[UploadFile, File(description="A video, audio, or image file")]


class TranscribeRequest(BaseModel):
    task: Literal["transcribe", "translate"] = "transcribe"


class LinkCreate(TranscribeRequest, VideoCreate):
    pass


@router.post("/videos/upload", status_code=201)
def add_recording(
    session: Db,
    user: CurrentUser,
    response: Response,
    file: Recording,
    task: Task = "transcribe",
    title: Annotated[str | None, Form(max_length=300)] = None,
) -> VideoOut:
    """Add a video, audio, or image file. Gemini writes its transcript."""
    received = media.receive(file.file, file.filename or "")
    try:
        video, created = service.add_recording(
            session,
            user.id,
            received,
            file.filename or "",
            (title or "").strip() or None,
            translate=task == "translate",
        )
    finally:
        received.path.unlink(missing_ok=True)
    if not created:
        response.status_code = 200
    return VideoOut.model_validate(video)


@router.put("/videos/{video_id}/media", status_code=202)
def upload_recording(
    video_id: int, session: Db, user: CurrentUser, file: Recording, task: Task = "transcribe"
) -> JobOut:
    """Make the transcript of a video from a file of it."""
    video = service.get_video(session, user.id, video_id)
    received = media.receive(file.file, file.filename or "")
    try:
        job = service.upload_recording(session, video, received, translate=task == "translate")
    finally:
        received.path.unlink(missing_ok=True)
    return JobOut.model_validate(job)


@router.post("/videos/link", status_code=201)
def add_link(body: LinkCreate, session: Db, user: CurrentUser, response: Response) -> VideoOut:
    """Add a video, audio, or image file from a direct link."""
    video, created = service.add_link(
        session, user.id, body.url, body.title, translate=body.task == "translate"
    )
    if not created:
        response.status_code = 200
    return VideoOut.model_validate(video)


@router.post("/videos/{video_id}/transcribe", status_code=202)
def transcribe_youtube(
    video_id: int, body: TranscribeRequest, session: Db, user: CurrentUser
) -> JobOut:
    """Have Gemini watch the YouTube video and write its transcript."""
    video = service.get_video(session, user.id, video_id)
    job = service.transcribe_youtube(session, video, translate=body.task == "translate")
    return JobOut.model_validate(job)


@router.get("/media/{key}", response_class=FileResponse)
def get_recording(key: str, session: Db, user: CurrentUser) -> FileResponse:
    """The file of an uploaded recording, for the player. Supports byte ranges."""
    _, path = service.recording_for(session, user.id, key)
    suffix = path[path.rfind(".") :]
    return FileResponse(path, media_type=media.TYPES[suffix])


@router.get("/videos/{video_id}/transcript")
def get_transcript(video_id: int, session: Db, user: CurrentUser) -> TranscriptOut:
    video = service.get_video(session, user.id, video_id)
    transcript = active_transcript(session, video.id)
    if transcript is None:
        raise AppError("needs_transcript", "This video has no transcript yet.", 404)
    rows = session.scalars(
        select(TranscriptSegment)
        .where(TranscriptSegment.transcript_id == transcript.id)
        .order_by(TranscriptSegment.idx)
    )
    return TranscriptOut(
        source=transcript.source,
        language=transcript.language,
        is_generated=transcript.is_generated,
        segments=[SegmentOut.model_validate(r) for r in rows],
    )


@router.post("/videos/{video_id}/reindex", status_code=202)
def reindex_video(video_id: int, session: Db, user: CurrentUser) -> JobOut:
    """Process the video again, for example after a failure or a settings change."""
    video = service.get_video(session, user.id, video_id)
    return JobOut.model_validate(service.retry_ingestion(session, video))


@router.get("/videos/{video_id}/job")
def get_video_job(video_id: int, session: Db, user: CurrentUser) -> JobOut:
    """The most recent processing job."""
    service.get_video(session, user.id, video_id)
    job = session.scalars(
        select(Job).where(Job.dedupe_key == f"ingest:{video_id}").order_by(Job.id.desc()).limit(1)
    ).first()
    if job is None:
        raise NotFound("Job")
    return JobOut.model_validate(job)
