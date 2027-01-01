"""From an uploaded transcript to a searchable index."""

import json

import pytest
from sqlalchemy import func, select

from app import worker
from app.config import get_settings
from app.database.models import Chunk, ChunkSet, ChunkVector, EmbeddingSet, User
from app.retrieval.faiss_index import VectorIndex
from app.services import indexing, ingest, videos
from tests.fakes import FakeEmbedder

LINES = [f"Point {i} explains gradient step number{i}." for i in range(60)]


@pytest.fixture
def video_id(client, monkeypatch):
    monkeypatch.setattr(videos, "fetch_metadata", lambda _: None)
    created = client.post("/api/v1/videos", json={"url": "aircAruvnKk"}).json()["id"]
    upload(client, created)
    assert worker.run_once()
    return created


def upload(client, video_id, lines=LINES):
    rows = [{"text": t, "start": i * 3.0, "duration": 3.0} for i, t in enumerate(lines)]
    files = {"file": ("t.json", json.dumps(rows).encode())}
    assert client.put(f"/api/v1/videos/{video_id}/transcript", files=files).status_code == 202


def active(session):
    return session.scalars(select(EmbeddingSet).where(EmbeddingSet.is_active)).one()


def load(embedding_set):
    return VectorIndex.load(indexing.index_file(embedding_set), embedding_set.checksum)


def test_hits_resolve_to_timed_chunks(client, db, video_id):
    assert client.get(f"/api/v1/videos/{video_id}").json()["status"] == "ready"
    with db() as s:
        index = load(active(s))
        vector_id, _ = index.search(FakeEmbedder().embed_query("number30"), 1)[0]
        chunk = s.get(Chunk, s.get(ChunkVector, vector_id).chunk_id)
        assert "number30" in chunk.text
        assert chunk.start_s <= 90 <= chunk.end_s
        assert (chunk.start_s, chunk.end_s) == (
            chunk.first_segment_idx * 3.0,
            chunk.last_segment_idx * 3.0 + 3,
        )
        # 400-token chunks need several 40-token windows.
        chunks = s.scalar(select(func.count(Chunk.id)))
        assert len(index) > chunks
        assert sorted(index.ids()) == sorted(s.scalars(select(ChunkVector.id)))


def test_reindex_reuses_intact_index_and_repairs_a_damaged_one(client, db, video_id):
    with db() as s:
        before = active(s)
    client.post(f"/api/v1/videos/{video_id}/reindex")
    worker.run_once()
    with db() as s:
        assert active(s).id == before.id
        indexing.index_file(before).write_bytes(b"damaged")
    client.post(f"/api/v1/videos/{video_id}/reindex")
    worker.run_once()
    with db() as s:
        assert len(load(active(s))) > 0
        assert s.scalar(select(func.count(EmbeddingSet.id))) == 1


def test_changed_settings_add_a_set_and_switch_to_it(client, db, video_id):
    with db() as s:
        s.scalars(select(User)).one().preferences = {
            "chunking": {"strategy": "sentence", "size": 50, "overlap": 10}
        }
    client.post(f"/api/v1/videos/{video_id}/reindex")
    worker.run_once()
    with db() as s:
        assert s.get(ChunkSet, active(s).chunk_set_id).strategy == "sentence"
        assert s.scalar(select(func.count(ChunkSet.id))) == 2


def test_transcript_uploaded_during_indexing_wins(client, db, video_id, monkeypatch):
    upload(client, video_id, ["Old words here."])
    real, calls = ingest.build_active_index, []

    def build(*args):
        real(*args)
        if not calls:
            upload(client, video_id, ["Brand new words here."])
        calls.append(args)

    monkeypatch.setattr(ingest, "build_active_index", build)
    worker.run_once()
    assert len(calls) == 2
    with db() as s:
        chunk_set = active(s).chunk_set_id
        assert s.scalars(select(Chunk.text).where(Chunk.chunk_set_id == chunk_set)).all() == [
            "Brand new words here."
        ]


def test_silent_transcript_fails_clearly(client, video_id):
    upload(client, video_id, ["[Music]"])
    worker.run_once()
    video = client.get(f"/api/v1/videos/{video_id}").json()
    assert (video["status"], video["error_code"]) == ("failed", "empty_transcript")


def test_delete_removes_index_files(client, video_id):
    folder = get_settings().data_dir / "indexes" / str(video_id)
    assert list(folder.iterdir())
    client.delete(f"/api/v1/videos/{video_id}")
    assert not folder.exists()
