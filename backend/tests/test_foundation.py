import json
import logging
import subprocess
import sys

import pytest
from alembic import command
from sqlalchemy import inspect, text

from app.api import health
from app.config import REPO_ROOT, Settings, get_settings
from app.database.session import get_engine
from app.jobs import queue
from app.logging import JsonFormatter

FAKE_KEY = "not-a-real-key-0123456789"


def test_migrations_match_models_and_reverse(database):
    command.check(database)
    command.downgrade(database, "base")
    assert set(inspect(get_engine()).get_table_names()) <= {"alembic_version"}
    command.upgrade(database, "head")
    with get_engine().connect() as conn:
        assert conn.scalar(text("SELECT count(*) FROM users")) == 1


def test_live(client):
    assert client.get("/api/v1/health/live").json() == {"status": "ok"}


def test_ready_reports_missing_then_present_worker(client, db):
    body = client.get("/api/v1/health/ready").json()
    assert (body["status"], body["database"], body["worker"]) == ("degraded", True, False)
    with db() as s:
        queue.beat(s, "w")
    assert client.get("/api/v1/health/ready").json()["status"] == "ok"


def test_ready_is_503_when_database_is_down(client, monkeypatch):
    def broken():
        raise ConnectionError

    monkeypatch.setattr(health, "session_scope", broken)
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 503
    assert response.json()["status"] == "unavailable"


def test_unknown_route_uses_error_shape(client):
    response = client.get("/api/v1/nope")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "http_error"
    assert response.headers["X-Request-ID"]


def test_key_is_never_exposed(client, monkeypatch):
    settings = Settings(llm_api_key=FAKE_KEY)
    assert FAKE_KEY not in repr(settings) + str(settings.model_dump())
    monkeypatch.setattr(get_settings(), "llm_api_key", settings.llm_api_key)
    response = client.get("/api/v1/health/ready")
    assert response.json()["llm_configured"] is True
    assert FAKE_KEY not in response.text


@pytest.mark.parametrize("blank", ["", "  "])
def test_blank_key_counts_as_missing(blank):
    assert Settings(llm_api_key=blank).llm_api_key is None


def test_log_lines_are_json():
    record = logging.LogRecord("x", logging.INFO, "", 0, "hi %s", ("there",), None)
    record.fields = {"job_id": 3}
    entry = json.loads(JsonFormatter().format(record))
    assert entry["message"] == "hi there"
    assert entry["job_id"] == 3


def scanner():
    sys.path.insert(0, str(REPO_ROOT / "scripts"))
    import check_secrets

    return check_secrets


# Built at run time so this file does not itself contain something key-shaped.
@pytest.mark.parametrize(
    "secret",
    ["AI" + "za" + "x" * 35, "AQ" + "." + "y" * 40, "gh" + "p_" + "a" * 36, "h" + "f_" + "b" * 34],
)
def test_secret_scanner_finds_keys_without_printing_them(secret):
    problems = scanner().check_file("src/a.ts", f"one\nconst k = '{secret}'")
    assert problems
    assert problems[0].startswith("src/a.ts:2")
    assert secret not in " ".join(problems)


def test_secret_scanner_env_rules():
    check = scanner().check_file
    assert check(".env", "A=1")
    assert check("backend/.env.local", "A=1")
    assert check(".env.example", "LLM_API_KEY=abc")
    assert not check(".env.example", "LLM_API_KEY=\nLLM_MODEL=gemini")


def test_repository_has_no_secrets():
    result = subprocess.run(
        [sys.executable, "scripts/check_secrets.py", "--all"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_env_file_is_ignored():
    result = subprocess.run(["git", "check-ignore", ".env", "backend/.env"], cwd=REPO_ROOT)
    assert result.returncode == 0
