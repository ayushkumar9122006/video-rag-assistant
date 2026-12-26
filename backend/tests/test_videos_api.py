import json

import pytest

from app import worker
from app.config import get_settings
from app.errors import AppError
from app.ingestion.autofetch import FetchedTranscript
from app.ingestion.youtube import VideoMetadata
from app.preprocessing.types import Segment
from app.services import ingest, videos

ID = "aircAruvnKk"
URL = f"https://youtu.be/{ID}"
ROWS = [
    {"text": "Gradient descent is an optimization algorithm.", "start": 120.5, "duration": 5.2},
    {"text": "It follows the slope 0.01 at a time.", "start": 125.7, "duration": 3.1},
]


@pytest.fixture(autouse=True)
def metadata(monkeypatch):
    monkeypatch.setattr(
        videos, "fetch_metadata", lambda _: VideoMetadata("Nets", "3B1B", "http://t")
    )


def add(client, url=URL):
    return client.post("/api/v1/videos", json={"url": url})


def upload(client, video_id, rows=ROWS):
    raw = rows if isinstance(rows, bytes) else json.dumps(rows).encode()
    return client.put(f"/api/v1/videos/{video_id}/transcript", files={"file": ("t.json", raw)})


def status(client, video_id):
    return client.get(f"/api/v1/videos/{video_id}").json()["status"]


def test_upload_flow_preserves_text_and_times(client):
    created = add(client)
    assert created.status_code == 201
    video = created.json()
    assert (video["title"], video["status"]) == ("Nets", "needs_transcript")

    assert upload(client, video["id"]).status_code == 202
    assert status(client, video["id"]) == "queued"
    assert worker.run_once()
    assert status(client, video["id"]) == "ready"

    transcript = client.get(f"/api/v1/videos/{video['id']}/transcript").json()
    assert [
        {"text": s["text"], "start": s["start_s"], "duration": s["duration_s"]}
        for s in transcript["segments"]
    ] == ROWS
    assert client.get(f"/api/v1/videos/{video['id']}/job").json()["status"] == "succeeded"
    assert client.get(f"/api/v1/videos/{video['id']}").json()["duration_s"] == pytest.approx(128.8)


def test_duplicate_video_returns_the_existing_one(client):
    first = add(client).json()
    again = add(client, f"https://www.youtube.com/watch?v={ID}&t=5")
    assert again.status_code == 200
    assert again.json()["id"] == first["id"]
    assert len(client.get("/api/v1/videos").json()) == 1


def test_same_transcript_twice_is_stored_once(client, db):
    video_id = add(client).json()["id"]
    upload(client, video_id)
    upload(client, video_id, [{"text": "other", "start": 0, "duration": 1}])
    upload(client, video_id)
    segments = client.get(f"/api/v1/videos/{video_id}/transcript").json()["segments"]
    assert len(segments) == 2


def test_errors(client):
    assert add(client, "https://example.com").json()["error"]["code"] == "invalid_url"
    assert client.get("/api/v1/videos/999").status_code == 404
    video_id = add(client).json()["id"]
    assert client.get(f"/api/v1/videos/{video_id}/transcript").status_code == 404
    assert upload(client, video_id, b"nonsense").json()["error"]["code"] == "invalid_transcript"
    assert client.post(f"/api/v1/videos/{video_id}/reindex").status_code == 409
    assert status(client, video_id) == "needs_transcript"


def test_upload_size_limit(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "max_upload_bytes", 10)
    assert upload(client, add(client).json()["id"]).status_code == 413


def test_delete(client):
    video_id = add(client).json()["id"]
    upload(client, video_id)
    assert client.delete(f"/api/v1/videos/{video_id}").status_code == 204
    assert client.get("/api/v1/videos").json() == []
    worker.run_once()  # the queued job finds nothing to do and does not crash


def test_metadata_outage_uses_placeholder_title(client, monkeypatch):
    monkeypatch.setattr(videos, "fetch_metadata", lambda _: None)
    assert ID in add(client).json()["title"]


def test_autofetch_success_and_failure(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "transcript_autofetch_enabled", True)
    fetched = FetchedTranscript([Segment("hello there", 0, 2)], "en", True)
    monkeypatch.setattr(ingest, "fetch_transcript", lambda *_: fetched)
    video_id = add(client).json()["id"]
    worker.run_once()
    assert client.get(f"/api/v1/videos/{video_id}/transcript").json()["is_generated"] is True

    def blocked(*_):
        raise AppError("fetch_blocked", "Upload instead.", 422)

    monkeypatch.setattr(ingest, "fetch_transcript", blocked)
    second = add(client, "https://youtu.be/bbbbbbbbbbb").json()["id"]
    worker.run_once()
    video = client.get(f"/api/v1/videos/{second}").json()
    assert (video["status"], video["error_code"]) == ("needs_transcript", "fetch_blocked")
