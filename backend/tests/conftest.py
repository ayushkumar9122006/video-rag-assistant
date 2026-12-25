"""Integration tests use a real PostgreSQL database, one per pytest-xdist worker."""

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
    from app.services import indexing
    from tests.fakes import FakeEmbedder

    monkeypatch.setattr(get_settings(), "data_dir", tmp_path / "data")
    monkeypatch.setattr(indexing, "embedder", FakeEmbedder)
    yield session_scope
    tables = ", ".join(t.name for t in Base.metadata.sorted_tables if t.name != "users")
    with get_engine().begin() as conn:
        conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
        conn.execute(text("UPDATE users SET preferences = '{}'"))


@pytest.fixture
def client(db):
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as test_client:
        yield test_client
