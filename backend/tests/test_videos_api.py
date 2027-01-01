import json

import pytest
from pydantic import SecretStr

from app import worker
from app.config import get_settings
from app.errors import AppError
from app.ingestion.autofetch import FetchedTranscript
from app.ingestion.gemini import Transcription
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


@pytest.fixture
def speech(monkeypatch):
    """Replace Gemini. Records how it was called."""
    calls = []

    def answer(source, translate, progress):
        calls.append({"source": source, "translate": translate})
        progress(0.5)
        language = "en" if translate else "hi"
        return Transcription([Segment("A parser shapes the output.", 1.5, 4.0)], language)

    def from_file(path, mime_type, *, translate, progress):
        return answer((path.read_bytes(), mime_type), translate, progress)

    def from_youtube(youtube_id, *, translate, progress):
        return answer(youtube_id, translate, progress)

    monkeypatch.setattr(get_settings(), "gemini_api_key", SecretStr("test-key"))
    monkeypatch.setattr(ingest.gemini, "from_file", from_file)
    monkeypatch.setattr(ingest.gemini, "from_youtube", from_youtube)
    return calls


def send(client, name="Lesson 1.mp4", data=b"sound", **form):
    return client.post("/api/v1/videos/upload", files={"file": (name, data)}, data=form)


def test_a_recording_is_transcribed_and_can_be_played(client, speech):
    created = send(client, task="translate")
    assert created.status_code == 201
    video = created.json()
    assert video["title"] == "Lesson 1"
    assert video["youtube_id"].startswith("~")
    assert worker.run_once()
    assert status(client, video["id"]) == "ready"

    transcript = client.get(f"/api/v1/videos/{video['id']}/transcript").json()
    assert (transcript["source"], transcript["language"]) == ("ai", "en")
    assert transcript["segments"][0]["start_s"] == 1.5
    assert speech == [{"source": (b"sound", "video/mp4"), "translate": True}]

    part = client.get(f"/api/v1/media/{video['youtube_id']}", headers={"Range": "bytes=1-3"})
    assert (part.status_code, part.content, part.headers["content-type"]) == (
        206,
        b"oun",
        "video/mp4",
    )

    folder = get_settings().data_dir / "media" / str(video["id"])
    assert client.delete(f"/api/v1/videos/{video['id']}").status_code == 204
    assert not folder.exists()
    assert client.get(f"/api/v1/media/{video['youtube_id']}").status_code == 404


def test_the_same_file_is_one_video(client, speech):
    first = send(client).json()
    again = send(client, name="copy.mp4")
    assert (again.status_code, again.json()["id"]) == (200, first["id"])


def test_a_recording_for_a_youtube_video_replaces_its_transcript(client, speech):
    video_id = add(client).json()["id"]
    upload(client, video_id)
    assert worker.run_once()

    files = {"file": ("talk.mp3", b"sound")}
    assert client.put(f"/api/v1/videos/{video_id}/media", files=files).status_code == 202
    assert worker.run_once()

    transcript = client.get(f"/api/v1/videos/{video_id}/transcript").json()
    assert (transcript["source"], transcript["language"]) == ("ai", "hi")
    assert status(client, video_id) == "ready"
    # YouTube plays it, so the file is not kept.
    assert not (get_settings().data_dir / "media" / str(video_id)).exists()


def test_a_failed_transcription_can_be_retried(client, speech, monkeypatch):
    def broken(*args, **kwargs):
        raise AppError("no_speech", "No speech was found in this recording.")

    monkeypatch.setattr(ingest.gemini, "from_file", broken)
    video_id = send(client).json()["id"]
    assert worker.run_once()
    assert status(client, video_id) == "failed"
    assert client.post(f"/api/v1/videos/{video_id}/reindex").status_code == 202


def test_recording_uploads_are_checked(client, monkeypatch):
    assert send(client, name="notes.txt").json()["error"]["code"] == "unsupported_media"
    assert send(client, data=b"").json()["error"]["code"] == "empty_file"
    monkeypatch.setattr(get_settings(), "max_media_bytes", 3)
    assert send(client).status_code == 413
    assert client.get("/api/v1/videos").json() == []
    assert list((get_settings().data_dir / "media").rglob("*.*")) == []


def test_a_youtube_video_is_transcribed_from_its_link(client, speech):
    video_id = add(client).json()["id"]
    response = client.post(f"/api/v1/videos/{video_id}/transcribe", json={})
    assert response.status_code == 202
    assert worker.run_once()
    assert status(client, video_id) == "ready"
    assert speech == [
        {
            "source": client.get(f"/api/v1/videos/{video_id}").json()["youtube_id"],
            "translate": False,
        }
    ]


def test_without_a_gemini_key_nothing_is_queued(client):
    video_id = add(client).json()["id"]
    for response in (
        client.post(f"/api/v1/videos/{video_id}/transcribe", json={}),
        send(client),
        client.post("/api/v1/videos/link", json={"url": "https://example.com/a.mp4"}),
    ):
        assert response.json()["error"]["code"] == "media_not_configured"
    assert status(client, video_id) == "needs_transcript"


def test_a_direct_link_is_downloaded(client, speech, monkeypatch):
    def fetch(url, types):
        yield "Talk.mp3", iter([b"so", b"und"])

    monkeypatch.setattr(videos.remote, "fetch", fetch)
    response = client.post("/api/v1/videos/link", json={"url": "https://example.com/Talk.mp3"})
    assert response.status_code == 201
    assert response.json()["youtube_id"].startswith("~a")
    assert worker.run_once()
    assert speech[0]["source"] == (b"sound", "audio/mpeg")
