from datetime import datetime
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import select

from app.api.deps import CurrentUser, Db
from app.api.schemas import CitationOut, PassageOut, Text, Title, VideoIds
from app.database.models import ChatSession, ChatSessionVideo, Message
from app.rag.prompts import Level
from app.retrieval.types import Strategy
from app.services import chat as service
from app.services.search import current_retrieval_config, search_videos

router = APIRouter(tags=["chat"])


class SearchRequest(BaseModel):
    query: Text
    video_ids: VideoIds
    strategy: Strategy | None = None
    top_k: int | None = None


class SearchResponse(BaseModel):
    strategy: Strategy
    timings_ms: dict[str, float]
    passages: list[PassageOut]


class SessionCreate(BaseModel):
    video_ids: VideoIds
    title: Title | None = None


class SessionOut(BaseModel):
    id: int
    title: str
    video_ids: list[int]
    created_at: datetime


class MessageCreate(BaseModel):
    content: Text
    level: Level = "intermediate"
    strategy: Strategy | None = None


class TraceOut(BaseModel):
    """How an answer was produced."""

    strategy: str
    passages: list[PassageOut]
    timings_ms: dict[str, float]
    reason: str | None
    level: str
    llm_model: str | None
    input_tokens: int
    output_tokens: int


class MessageOut(BaseModel):
    id: int
    role: Literal["user", "assistant"]
    content: str
    outcome: Literal["answered", "insufficient_evidence"] | None
    not_covered: str | None
    search_query: str | None
    citations: list[CitationOut]
    trace: TraceOut | None
    created_at: datetime


class Exchange(BaseModel):
    question: MessageOut
    answer: MessageOut


def message_out(m: Message) -> MessageOut:
    trace = None
    if m.trace:
        trace = TraceOut(
            strategy=m.trace["retrieval"]["strategy"],
            **{k: m.trace[k] for k in TraceOut.model_fields if k != "strategy"},
        )
    return MessageOut(
        id=m.id,
        role=m.role,  # type: ignore[arg-type]
        content=m.content,
        outcome=m.outcome,  # type: ignore[arg-type]
        not_covered=m.not_covered,
        search_query=m.search_query,
        trace=trace,
        created_at=m.created_at,
        citations=[
            CitationOut(
                ordinal=c.ordinal,
                video_id=c.video_id,
                youtube_id=c.video.youtube_id,
                title=c.video.title,
                quote=c.quote,
                start_s=c.start_s,
                end_s=c.end_s,
            )
            for c in m.citations
        ],
    )


def session_out(chat: ChatSession, video_ids: list[int]) -> SessionOut:
    return SessionOut(id=chat.id, title=chat.title, video_ids=video_ids, created_at=chat.created_at)


@router.post("/search")
def search(body: SearchRequest, session: Db, user: CurrentUser) -> SearchResponse:
    """Find passages without generating an answer. Needs no language model."""
    videos = service.owned_videos(session, user.id, body.video_ids)
    config = current_retrieval_config(user, strategy=body.strategy, top_k=body.top_k)
    config = config.for_videos(len(videos))
    result = search_videos(session, body.video_ids, body.query, config)
    by_id = {v.id: v for v in videos}
    return SearchResponse(
        strategy=config.strategy,
        timings_ms=result.timings_ms,
        passages=[PassageOut.model_validate(service.describe_hit(h, by_id)) for h in result.hits],
    )


@router.post("/sessions", status_code=201)
def create_session(body: SessionCreate, session: Db, user: CurrentUser) -> SessionOut:
    chat = service.create_session(session, user.id, body.video_ids, body.title)
    return session_out(chat, service.session_video_ids(session, chat.id))


@router.get("/sessions")
def list_sessions(session: Db, user: CurrentUser, video_id: int | None = None) -> list[SessionOut]:
    """Newest first. With `video_id`, only conversations about that single video."""
    chats = session.scalars(
        select(ChatSession).where(ChatSession.user_id == user.id).order_by(ChatSession.id.desc())
    ).all()
    scope: dict[int, list[int]] = {c.id: [] for c in chats}
    for sid, vid in session.execute(
        select(ChatSessionVideo.session_id, ChatSessionVideo.video_id)
        .where(ChatSessionVideo.session_id.in_(scope))
        .order_by(ChatSessionVideo.id)
    ):
        scope[sid].append(vid)
    return [
        session_out(c, scope[c.id])
        for c in chats
        if scope[c.id] and (video_id is None or scope[c.id] == [video_id])
    ]


@router.delete("/sessions/{session_id}", status_code=204)
def delete_session(session_id: int, session: Db, user: CurrentUser) -> None:
    service.delete_chat(session, service.get_chat(session, user.id, session_id))


@router.get("/sessions/{session_id}/messages")
def list_messages(session_id: int, session: Db, user: CurrentUser) -> list[MessageOut]:
    chat = service.get_chat(session, user.id, session_id)
    return [message_out(m) for m in service.list_messages(session, chat.id)]


@router.post("/sessions/{session_id}/messages", status_code=201)
def send_message(session_id: int, body: MessageCreate, session: Db, user: CurrentUser) -> Exchange:
    chat = service.get_chat(session, user.id, session_id)
    config = current_retrieval_config(user, strategy=body.strategy)
    asked, reply = service.send_message(session, user, chat, body.content, config, body.level)
    return Exchange(question=message_out(asked), answer=message_out(reply))
