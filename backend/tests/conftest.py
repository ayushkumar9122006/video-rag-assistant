"""Integration tests use a real PostgreSQL database, one per pytest-xdist worker."""

import json
import os

import pytest
from sqlalchemy import create_engine, make_url, text

BASE_URL = make_url(
    os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://yti:yti@localhost:5432/yti")
)
DB_NAME = f"yti_test_{os.environ.get('PYTEST_XDIST_WORKER', 'main')}"
# Set before the app reads its settings. Tests must never see a developer's .env values.
os.environ["DATABASE_URL"] = BASE_URL.set(database=DB_NAME).render_as_string(hide_password=False)
os.environ["LLM_API_KEY"] = ""
os.environ["GEMINI_API_KEY"] = ""
os.environ["WARM_MODELS"] = "false"
os.environ["TRANSCRIPT_AUTOFETCH_ENABLED"] = "false"


def pytest_collection_modifyitems(items):
    for marker, variable in (("models", "RUN_MODEL_TESTS"), ("live", "RUN_LIVE_TESTS")):
        if not os.environ.get(variable):
            skip = pytest.mark.skip(reason=f"set {variable}=1 to run")
            for item in items:
                if marker in item.keywords:
                    item.add_marker(skip)


@pytest.fixture(scope="session")
def database():
    from alembic import command
    from alembic.config import Config

    from app.config import REPO_ROOT
    from app.database.session import get_engine

    admin = create_engine(BASE_URL, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text(f"DROP DATABASE IF EXISTS {DB_NAME} WITH (FORCE)"))
        conn.execute(text(f"CREATE DATABASE {DB_NAME}"))
    config = Config(str(REPO_ROOT / "backend" / "alembic.ini"))
    command.upgrade(config, "head")
    yield config
    get_engine().dispose()
    with admin.connect() as conn:
        conn.execute(text(f"DROP DATABASE {DB_NAME} WITH (FORCE)"))
    admin.dispose()


@pytest.fixture
def db(database, tmp_path, monkeypatch):
    """A clean database and an empty index directory."""
    from app.config import get_settings
    from app.database.base import Base
    from app.database.session import get_engine, session_scope
    from app.services import indexing, search
    from tests.fakes import FakeEmbedder, FakeReranker

    monkeypatch.setattr(get_settings(), "data_dir", tmp_path / "data")
    monkeypatch.setattr(indexing, "embedder", FakeEmbedder)
    monkeypatch.setattr(search, "reranker", FakeReranker)
    search._videos.clear()
    search._keywords.clear()
    yield session_scope
    tables = ", ".join(t.name for t in Base.metadata.sorted_tables if t.name != "users")
    with get_engine().begin() as conn:
        conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
        conn.execute(text("UPDATE users SET preferences = '{}'"))


@pytest.fixture
def llm(monkeypatch):
    """Install a fake language model: llm(reply, ...) returns it."""
    from app.llm import openai_compatible
    from tests.fakes import FakeLLM

    def install(*replies):
        fake = FakeLLM(*replies)
        monkeypatch.setattr(openai_compatible, "get_llm", lambda: fake)
        return fake

    return install


@pytest.fixture
def add_video(client, monkeypatch):
    """Add and process a video whose captions are the given lines, 10 seconds each."""
    from app import worker
    from app.ingestion.youtube import VideoMetadata
    from app.services import videos

    def add(youtube_id, title, lines):
        monkeypatch.setattr(
            videos, "fetch_metadata", lambda _: VideoMetadata(title, "Channel", "t")
        )
        video_id = client.post("/api/v1/videos", json={"url": youtube_id}).json()["id"]
        rows = [{"text": t, "start": i * 10.0, "duration": 10.0} for i, t in enumerate(lines)]
        files = {"file": ("t.json", json.dumps(rows).encode())}
        client.put(f"/api/v1/videos/{video_id}/transcript", files=files)
        assert worker.run_once()
        assert client.get(f"/api/v1/videos/{video_id}").json()["status"] == "ready"
        return video_id

    return add


@pytest.fixture
def client(db):
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as test_client:
        yield test_client
