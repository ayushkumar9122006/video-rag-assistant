"""Summaries, notes, comparisons, quizzes, collections, and the user's own notes."""

from collections.abc import Sequence
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import delete, select

from app.api.deps import CurrentUser, Db
from app.api.schemas import Orm, Title, VideoIds
from app.database.models import (
    Collection,
    CollectionVideo,
    LibraryItem,
    Note,
    QuizAttempt,
    StudyMaterial,
    StudyMaterialVideo,
    Video,
)
from app.education.generate import Difficulty, Style
from app.education.schemas import Comparison, Notes, SourceRef, Summary
from app.errors import NotFound
from app.services import education as service
from app.services.chat import owned_videos

router = APIRouter()
Kind = Literal["summary", "notes", "comparison", "quiz"]


# Study material


class MaterialCreate(BaseModel):
    kind: Kind
    video_ids: VideoIds
    style: Style = Field("short", description="Summaries only")
    difficulty: Difficulty = Field("medium", description="Quizzes only")
    question_count: int = Field(5, ge=1, le=20, description="Quizzes only")


class VideoRef(Orm):
    id: int
    youtube_id: str
    title: str


class MaterialOut(BaseModel):
    id: int
    kind: Kind
    title: str
    options: dict[str, Any]
    status: Literal["pending", "ready", "failed"]
    error_message: str | None
    videos: list[VideoRef]
    created_at: datetime


class QuizQuestion(BaseModel):
    """A question without its answer."""

    topic: str
    question: str
    options: list[str]


class QuizQuestions(BaseModel):
    kind: Literal["quiz"] = "quiz"
    questions: list[QuizQuestion]


Content = Annotated[Summary | Notes | Comparison | QuizQuestions, Field(discriminator="kind")]


class MaterialDetail(MaterialOut):
    content: Content | None


class AttemptCreate(BaseModel):
    answers: list[int | None] = Field(description="Chosen option per question, or null if skipped")


class QuestionResult(BaseModel):
    selected: int | None
    correct_index: int
    is_correct: bool
    explanation: str
    source: SourceRef


class AttemptSummary(Orm):
    id: int
    score: int
    total: int
    created_at: datetime


class AttemptOut(AttemptSummary):
    results: list[QuestionResult]


def _material(m: StudyMaterial, videos: Sequence[Video]) -> dict[str, Any]:
    return {
        "id": m.id,
        "kind": m.kind,
        "title": m.title,
        "options": m.options,
        "status": m.status,
        "error_message": m.error_message,
        "created_at": m.created_at,
        "videos": [VideoRef.model_validate(v) for v in videos],
    }


@router.post("/materials", status_code=202, tags=["materials"])
def create_material(body: MaterialCreate, session: Db, user: CurrentUser) -> MaterialOut:
    """Start generating. Poll the material until its status is no longer `pending`."""
    options: dict[str, Any] = {}
    if body.kind == "summary":
        options = {"style": body.style}
    elif body.kind == "quiz":
        options = {"difficulty": body.difficulty, "count": body.question_count}
    m = service.create(session, user, body.kind, body.video_ids, options)
    return MaterialOut(**_material(m, service.videos_of(session, [m.id])[m.id]))


@router.get("/materials", tags=["materials"])
def list_materials(
    session: Db, user: CurrentUser, kind: Kind | None = None, video_id: int | None = None
) -> list[MaterialOut]:
    query = select(StudyMaterial).where(StudyMaterial.user_id == user.id)
    if kind:
        query = query.where(StudyMaterial.kind == kind)
    if video_id is not None:
        query = query.where(
            StudyMaterial.id.in_(
                select(StudyMaterialVideo.material_id).where(
                    StudyMaterialVideo.video_id == video_id
                )
            )
        )
    found = session.scalars(query.order_by(StudyMaterial.id.desc())).all()
    videos = service.videos_of(session, [m.id for m in found])
    return [MaterialOut(**_material(m, videos[m.id])) for m in found]


@router.get("/materials/{material_id}", tags=["materials"])
def get_material(material_id: int, session: Db, user: CurrentUser) -> MaterialDetail:
    """Quizzes come without answers. Submit an attempt to see them."""
    m = service.get(session, user.id, material_id)
    videos = service.videos_of(session, [m.id])[m.id]
    return MaterialDetail(**_material(m, videos), content=m.content)  # type: ignore[arg-type]


@router.post("/materials/{material_id}/retry", status_code=202, tags=["materials"])
def retry_material(material_id: int, session: Db, user: CurrentUser) -> None:
    service.retry(session, service.get(session, user.id, material_id))


@router.delete("/materials/{material_id}", status_code=204, tags=["materials"])
def delete_material(material_id: int, session: Db, user: CurrentUser) -> None:
    session.delete(service.get(session, user.id, material_id))


def _attempt(attempt: QuizAttempt, questions: list[dict[str, Any]]) -> AttemptOut:
    return AttemptOut(
        id=attempt.id,
        score=attempt.score,
        total=attempt.total,
        created_at=attempt.created_at,
        results=[
            QuestionResult(
                selected=selected,
                correct_index=q["correct_index"],
                is_correct=selected == q["correct_index"],
                explanation=q["explanation"],
                source=q["source"],
            )
            for selected, q in zip(attempt.answers, questions, strict=True)
        ],
    )


@router.post("/materials/{material_id}/attempts", status_code=201, tags=["materials"])
def submit_attempt(
    material_id: int, body: AttemptCreate, session: Db, user: CurrentUser
) -> AttemptOut:
    material = service.get(session, user.id, material_id)
    attempt = service.submit_quiz(session, material, body.answers)
    return _attempt(attempt, service.ready_quiz(material)["questions"])


@router.get("/materials/{material_id}/attempts", tags=["materials"])
def list_attempts(material_id: int, session: Db, user: CurrentUser) -> list[AttemptSummary]:
    material = service.get(session, user.id, material_id)
    return [AttemptSummary.model_validate(a) for a in service.attempts(session, material.id)]


# Collections


class CollectionWrite(BaseModel):
    name: Title
    description: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] = ""
    video_ids: list[int] = Field(default=[], max_length=50)


class CollectionOut(BaseModel):
    id: int
    name: str
    description: str
    video_ids: list[int]
    created_at: datetime


def _collection(session: Db, user_id: int, collection_id: int) -> Collection:
    found = session.get(Collection, collection_id)
    if found is None or found.user_id != user_id:
        raise NotFound("Collection")
    return found


def _collections_out(
    session: Db, user_id: int, collections: Sequence[Collection]
) -> list[CollectionOut]:
    members: dict[int, list[int]] = {c.id: [] for c in collections}
    for collection_id, video_id in session.execute(
        select(CollectionVideo.collection_id, CollectionVideo.video_id)
        .join(LibraryItem, LibraryItem.video_id == CollectionVideo.video_id)
        .where(CollectionVideo.collection_id.in_(members), LibraryItem.user_id == user_id)
        .order_by(CollectionVideo.id)
    ):
        members[collection_id].append(video_id)
    return [
        CollectionOut(
            id=c.id,
            name=c.name,
            description=c.description,
            video_ids=members[c.id],
            created_at=c.created_at,
        )
        for c in collections
    ]


def _set_videos(session: Db, user_id: int, collection_id: int, video_ids: list[int]) -> None:
    videos = owned_videos(session, user_id, video_ids) if video_ids else []
    session.execute(delete(CollectionVideo).where(CollectionVideo.collection_id == collection_id))
    session.add_all([CollectionVideo(collection_id=collection_id, video_id=v.id) for v in videos])
    session.flush()


@router.get("/collections", tags=["collections"])
def list_collections(session: Db, user: CurrentUser) -> list[CollectionOut]:
    found = session.scalars(
        select(Collection).where(Collection.user_id == user.id).order_by(Collection.name)
    ).all()
    return _collections_out(session, user.id, found)


@router.post("/collections", status_code=201, tags=["collections"])
def create_collection(body: CollectionWrite, session: Db, user: CurrentUser) -> CollectionOut:
    collection = Collection(user_id=user.id, name=body.name, description=body.description)
    session.add(collection)
    session.flush()
    _set_videos(session, user.id, collection.id, body.video_ids)
    return _collections_out(session, user.id, [collection])[0]


@router.put("/collections/{collection_id}", tags=["collections"])
def update_collection(
    collection_id: int, body: CollectionWrite, session: Db, user: CurrentUser
) -> CollectionOut:
    collection = _collection(session, user.id, collection_id)
    collection.name, collection.description = body.name, body.description
    _set_videos(session, user.id, collection.id, body.video_ids)
    return _collections_out(session, user.id, [collection])[0]


@router.delete("/collections/{collection_id}", status_code=204, tags=["collections"])
def delete_collection(collection_id: int, session: Db, user: CurrentUser) -> None:
    """Delete the collection. Its videos stay in the library."""
    session.delete(_collection(session, user.id, collection_id))


# The user's own notes


class NoteWrite(BaseModel):
    title: Title
    body: Annotated[str, StringConstraints(strip_whitespace=True, max_length=50_000)] = ""
    video_id: int | None = None
    start_s: float | None = Field(None, ge=0, description="A moment in the video")


class NoteOut(Orm):
    id: int
    title: str
    body: str
    video_id: int | None
    start_s: float | None
    created_at: datetime


def _note(session: Db, user_id: int, note_id: int) -> Note:
    found = session.get(Note, note_id)
    if found is None or found.user_id != user_id:
        raise NotFound("Note")
    return found


def _write_note(session: Db, user_id: int, note: Note, body: NoteWrite) -> NoteOut:
    if body.video_id is not None:
        owned_videos(session, user_id, [body.video_id])
    note.title, note.body, note.video_id = body.title, body.body, body.video_id
    note.start_s = body.start_s if body.video_id is not None else None
    session.add(note)
    session.flush()
    return NoteOut.model_validate(note)


@router.get("/notes", tags=["notes"])
def list_notes(session: Db, user: CurrentUser, video_id: int | None = None) -> list[NoteOut]:
    query = select(Note).where(Note.user_id == user.id)
    if video_id is not None:
        query = query.where(Note.video_id == video_id)
    return [NoteOut.model_validate(n) for n in session.scalars(query.order_by(Note.id.desc()))]


@router.post("/notes", status_code=201, tags=["notes"])
def create_note(body: NoteWrite, session: Db, user: CurrentUser) -> NoteOut:
    return _write_note(session, user.id, Note(user_id=user.id), body)


@router.put("/notes/{note_id}", tags=["notes"])
def update_note(note_id: int, body: NoteWrite, session: Db, user: CurrentUser) -> NoteOut:
    return _write_note(session, user.id, _note(session, user.id, note_id), body)


@router.delete("/notes/{note_id}", status_code=204, tags=["notes"])
def delete_note(note_id: int, session: Db, user: CurrentUser) -> None:
    session.delete(_note(session, user.id, note_id))
