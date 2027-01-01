"""Application settings, read from the environment or a local .env file."""

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", ".env"), extra="ignore", protected_namespaces=()
    )

    database_url: str = "postgresql+psycopg://yti:yti@localhost:5432/yti"
    data_dir: Path = REPO_ROOT / "data" / "processed"
    experiments_dir: Path = REPO_ROOT / "experiments"
    cors_origins: list[str] = ["http://localhost:5173"]
    log_level: str = "INFO"

    transcript_autofetch_enabled: bool = False
    transcript_languages: list[str] = ["en"]
    max_upload_bytes: int = 5_000_000
    max_segments: int = 50_000

    # Transcripts from video, audio, photos, and YouTube links, written by Gemini.
    # The key falls back to LLM_API_KEY when that is a Gemini key.
    gemini_api_key: SecretStr | None = None
    # A stronger model than the one that answers: the lite model's times drifted (EXPERIMENTS.md).
    media_model: str = "gemini-3.5-flash"
    media_timeout_s: float = 1200.0
    max_media_bytes: int = 1_000_000_000

    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_batch_size: int = 32
    reranker_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    chunk_strategy: str = "fixed"
    chunk_size: int = 400
    chunk_overlap: int = 80

    warm_models: bool = True

    llm_api_key: SecretStr | None = None
    llm_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai"
    llm_model: str = "gemini-3.5-flash-lite"
    llm_timeout_s: float = 60.0
    history_messages: int = 6

    worker_poll_s: float = 1.0
    job_lease_s: int = 120
    job_max_attempts: int = 3

    @field_validator("llm_api_key", "gemini_api_key", mode="before")
    @classmethod
    def _blank_key_is_none(cls, value: object) -> object:
        return None if isinstance(value, str) and not value.strip() else value


@lru_cache
def get_settings() -> Settings:
    return Settings()
