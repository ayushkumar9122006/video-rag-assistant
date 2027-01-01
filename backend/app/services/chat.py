"""Conversations about a set of videos."""

from collections.abc import Sequence
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.models import (
    ChatSession,
    ChatSessionVideo,
    LibraryItem,
    Message,
    MessageCitation,
    User,
    Video,
)
from app.errors import AppError, NotFound
from app.llm import openai_compatible
from app.rag import prompts
from app.rag.pipeline import Answer, answer_question
from app.retrieval.types import Hit, RetrievalConfig
from app.services.search import search_videos


def owned_videos(session: Session, user_id: int, video_ids: Sequence[int]) -> list[Video]:
    """The videos in the given order. Fails if any is not in the user's library."""
    rows = session.scalars(
        select(Video)
        .join(LibraryItem, LibraryItem.video_id == Video.id)
        .where(LibraryItem.user_id == user_id, Video.id.in_(video_ids))
    )
    found = {v.id: v for v in rows}
    if not video_ids or set(found) != set(video_ids):
        raise NotFound("Video")
    return [found[i] for i in dict.fromkeys(video_ids)]


def create_session(
    session: Session, user_id: int, video_ids: Sequence[int], title: str | None
) -> ChatSession:
    videos = owned_videos(session, user_id, video_ids)
    chat = ChatSession(user_id=user_id, title=title or "New conversation")
    session.add(chat)
    session.flush()
    session.add_all([ChatSessionVideo(session_id=chat.id, video_id=v.id) for v in videos])
    session.flush()
    return chat


def get_chat(session: Session, user_id: int, session_id: int) -> ChatSession:
    chat = session.get(ChatSession, session_id)
    if chat is None or chat.user_id != user_id:
        raise NotFound("Conversation")
    return chat


def session_video_ids(session: Session, session_id: int) -> list[int]:
    return list(
        session.scalars(
            select(ChatSessionVideo.video_id)
            .where(ChatSessionVideo.session_id == session_id)
            .order_by(ChatSessionVideo.id)
        )
    )


def list_messages(session: Session, session_id: int) -> Sequence[Message]:
    return session.scalars(
        select(Message).where(Message.session_id == session_id).order_by(Message.id)
    ).all()


def _history(session: Session, session_id: int) -> list[tuple[str, str]]:
    """Recent turns, oldest first. Long answers are shortened to bound the prompt."""
    recent = session.execute(
        select(Message.role, Message.content)
        .where(Message.session_id == session_id)
        .order_by(Message.id.desc())
        .limit(get_settings().history_messages)
    ).all()
    return [(role, content[:1500]) for role, content in reversed(recent)]


def describe_hit(hit: Hit, videos: dict[int, Video]) -> dict[str, Any]:
    p = hit.passage
    return {
        "chunk_id": p.chunk_id,
        "video_id": p.video_id,
        "youtube_id": videos[p.video_id].youtube_id,
        "title": videos[p.video_id].title,
        "text": p.text,
        "start_s": p.start,
        "end_s": p.end,
        "scores": {k: {"rank": s.rank, "score": round(s.score, 5)} for k, s in hit.stages.items()},
    }


def build_trace(
    answer: Answer, config: RetrievalConfig, level: str, videos: dict[int, Video]
) -> dict[str, Any]:
    return {
        "retrieval": config.model_dump(),
        "passages": [describe_hit(h, videos) for h in answer.hits],
        "timings_ms": answer.timings_ms | {"llm": round(answer.usage.latency_ms, 1)},
        "reason": answer.reason,
        "level": level,
        "prompt_version": prompts.ANSWER_VERSION,
        "llm_model": answer.usage.model,
        "llm_calls": answer.usage.calls,
        "input_tokens": answer.usage.input_tokens,
        "output_tokens": answer.usage.output_tokens,
    }


def ask(
    session: Session,
    videos: Sequence[Video],
    question: str,
    config: RetrievalConfig,
    level: prompts.Level,
    history: Sequence[tuple[str, str]] = (),
) -> tuple[Answer, dict[str, Any]]:
    """Answer from the given videos and describe how it was done."""
    llm = openai_compatible.get_llm()
    ids = [v.id for v in videos]
    config = config.for_videos(len(ids))
    answer = answer_question(
        question,
        search=lambda q: search_videos(session, ids, q, config),
        config=config,
        llm=llm,
        titles={v.id: v.title for v in videos},
        history=history,
        level=level,
    )
    return answer, build_trace(answer, config, level, {v.id: v for v in videos})


def send_message(
    session: Session,
    user: User,
    chat: ChatSession,
    question: str,
    config: RetrievalConfig,
    level: prompts.Level,
) -> tuple[Message, Message]:
    """Nothing is saved if answering fails, so the user can simply retry."""
    ids = session_video_ids(session, chat.id)
    if not ids:
        raise AppError("no_videos", "The videos in this conversation were removed.", 409)
    videos = owned_videos(session, user.id, ids)
    history = _history(session, chat.id)
    session.commit()
    answer, trace = ask(session, videos, question, config, level, history)

    asked = Message(session_id=chat.id, role="user", content=question)
    session.add(asked)
    session.flush()  # keeps the question before the answer
    reply = Message(
        session_id=chat.id,
        role="assistant",
        content=answer.content,
        outcome=answer.outcome,
        not_covered=answer.not_covered,
        search_query=answer.query,
        trace=trace,
        citations=[
            MessageCitation(
                ordinal=i,
                video_id=c.video_id,
                chunk_id=c.chunk_id,
                quote=c.quote,
                start_s=c.start,
                end_s=c.end,
            )
            for i, c in enumerate(answer.citations, 1)
        ],
    )
    session.add(reply)
    if not history:
        chat.title = question[:80]
    session.flush()
    return asked, reply


def delete_chat(session: Session, chat: ChatSession) -> None:
    session.execute(delete(ChatSession).where(ChatSession.id == chat.id))
