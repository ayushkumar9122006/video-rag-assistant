import json

from app.config import get_settings


def test_experiments_are_read_from_files(client, tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "experiments_dir", tmp_path)
    assert client.get("/api/v1/evaluation/experiments").json() == []
    record = {
        "id": "E1",
        "title": "Chunking",
        "question": "Which?",
        "created_at": "2026-01-01T00:00:00Z",
        "git_commit": "abc",
        "models": {},
        "environment": {},
        "primary_metric": "mrr",
        "dataset": {
            "name": "d",
            "version": "1",
            "content_hash": "x",
            "split": "test",
            "questions": 2,
            "videos": 1,
            "review_status": "unreviewed",
        },
        "variants": [
            {
                "name": "fixed",
                "config": {},
                "questions": 2,
                "metrics": {"mrr": {"mean": 0.5, "low": 0.1, "high": 0.9}},
            }
        ],
    }
    (tmp_path / "E1.json").write_text(json.dumps(record))
    (tmp_path / "E2.json").write_text("{broken")
    [found] = client.get("/api/v1/evaluation/experiments").json()
    assert found["variants"][0]["metrics"]["mrr"]["mean"] == 0.5
