from typing import Annotated, Any

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from app.api.deps import Config, CurrentUser, Db
from app.chunking.chunkers import ChunkConfig
from app.retrieval.types import RetrievalConfig
from app.services.indexing import current_chunk_config
from app.services.search import current_retrieval_config

router = APIRouter(prefix="/settings", tags=["settings"])


class SettingsOut(BaseModel):
    chunking: ChunkConfig
    retrieval: RetrievalConfig
    embedding_model: str
    reranker_model: str
    llm_model: str
    llm_configured: bool = Field(description="Whether a key is set. The key is never returned.")
    transcript_autofetch_enabled: bool


class SettingsPatch(BaseModel):
    """Complete replacements. New chunking applies when a video is processed again."""

    model_config = ConfigDict(extra="forbid")
    chunking: ChunkConfig | None = None
    retrieval: Annotated[RetrievalConfig | None, Field()] = None


@router.get("")
def get_preferences(session: Db, user: CurrentUser, settings: Config) -> SettingsOut:
    return SettingsOut(
        chunking=current_chunk_config(session),
        retrieval=current_retrieval_config(user),
        embedding_model=settings.embedding_model,
        reranker_model=settings.reranker_model,
        llm_model=settings.llm_model,
        llm_configured=settings.llm_api_key is not None,
        transcript_autofetch_enabled=settings.transcript_autofetch_enabled,
    )


@router.patch("")
def update_preferences(
    body: SettingsPatch, session: Db, user: CurrentUser, settings: Config
) -> SettingsOut:
    changes: dict[str, Any] = body.model_dump(exclude_none=True)
    # Assign a new dict: SQLAlchemy does not track changes inside JSON.
    user.preferences = user.preferences | changes
    session.flush()
    return get_preferences(session, user, settings)
