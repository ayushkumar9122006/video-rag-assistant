import pytest

from app.errors import AppError
from tests.fakes import sources_in

LINES = [
    "Gradient descent lowers the cost by following the slope downhill.",
    "Bananas are yellow and grow in large bunches on tall plants.",
    "The learning rate sets the size of each step you take.",
]


def cite(words, quote):
    def reply(messages):
        label = next(k for k, (_, t) in sources_in(messages).items() if words in t)
        return {
            "answerable": True,
            "not_covered": None,
            "claims": [
                {
                    "text": "It follows the slope.",
                    "evidence": [{"source_id": label, "quote": quote}],
                }
            ],
        }

    return reply


@pytest.fixture
def video_id(add_video, client):
    client.patch(
        "/api/v1/settings", json={"chunking": {"strategy": "sentence", "size": 20, "overlap": 0}}
    )
    return add_video("aircAruvnKk", "Nets", LINES)


@pytest.fixture
def session_id(client, video_id):
    return client.post("/api/v1/sessions", json={"video_ids": [video_id]}).json()["id"]


def send(client, session_id, content="How does gradient descent lower cost?", **extra):
    return client.post(
        f"/api/v1/sessions/{session_id}/messages", json={"content": content, **extra}
    )


def use_strategy(client, strategy):
    retrieval = client.get("/api/v1/settings").json()["retrieval"] | {"strategy": strategy}
    assert client.patch("/api/v1/settings", json={"retrieval": retrieval}).status_code == 200


def test_ask_and_reload(client, session_id, video_id, llm):
    use_strategy(client, "hybrid_reranked")
    llm(cite("slope", "following the slope downhill"))
    response = send(client, session_id)
    assert response.status_code == 201
    answer = response.json()["answer"]
    assert answer["outcome"] == "answered"
    assert answer["content"] == "It follows the slope. [^1]"
    [citation] = answer["citations"]
    assert (citation["video_id"], citation["youtube_id"], citation["title"]) == (
        video_id,
        "aircAruvnKk",
        "Nets",
    )
    assert (citation["start_s"], citation["end_s"]) == (0.0, 10.0)
    assert answer["trace"]["llm_model"] == "fake-model"
    assert answer["trace"]["passages"][0]["scores"]["rerank"]["rank"] == 1

    saved = client.get(f"/api/v1/sessions/{session_id}/messages").json()
    assert [m["role"] for m in saved] == ["user", "assistant"]
    assert saved[1] == answer
    [listed] = client.get("/api/v1/sessions", params={"video_id": video_id}).json()
    assert listed["title"] == "How does gradient descent lower cost?"


def test_follow_up_uses_history(client, session_id, llm):
    llm(cite("slope", "following the slope downhill"))
    send(client, session_id)
    fake = llm({"question": "What is the learning rate?"}, cite("rate", "the size of each step"))
    answer = send(client, session_id, "and the rate?").json()["answer"]
    assert answer["search_query"] == "What is the learning rate?"
    assert answer["citations"][0]["start_s"] == 20.0
    assert "How does gradient descent" in fake.prompts[0][1]["content"]


def test_unrelated_question_is_declined_without_asking_the_model(client, session_id, llm):
    fake = llm()
    answer = send(client, session_id, "Who won the 1998 World Cup?").json()["answer"]
    assert answer["outcome"] == "insufficient_evidence"
    assert answer["trace"]["reason"] == "low_relevance"
    assert fake.prompts == []


def test_insufficient_evidence_is_explicit(client, session_id, llm):
    llm({"answerable": False, "claims": [], "not_covered": None})
    answer = send(
        client, session_id, "Who invented the learning rate for gradient descent?"
    ).json()["answer"]
    assert answer["outcome"] == "insufficient_evidence"
    assert answer["citations"] == []
    assert answer["trace"]["reason"] == "model_declined"


def test_without_a_key_search_works_and_chat_explains(client, session_id, video_id):
    response = send(client, session_id)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "llm_not_configured"
    found = client.post("/api/v1/search", json={"query": "learning rate", "video_ids": [video_id]})
    assert found.json()["passages"][0]["start_s"] == 20.0


def test_failed_answer_saves_nothing(client, session_id, llm):
    llm(AppError("llm_unavailable", "Down.", 503))
    assert send(client, session_id).status_code == 503
    assert client.get(f"/api/v1/sessions/{session_id}/messages").json() == []


def test_strategy_can_be_chosen(client, video_id):
    for strategy in ("vector", "bm25", "hybrid", "hybrid_reranked"):
        body = {"query": "learning rate", "video_ids": [video_id], "strategy": strategy}
        result = client.post("/api/v1/search", json=body).json()
        assert result["strategy"] == strategy
        assert "learning rate" in result["passages"][0]["text"]


def test_settings_round_trip(client):
    before = client.get("/api/v1/settings").json()
    assert before["retrieval"]["strategy"] == "hybrid"
    changed = before["retrieval"] | {"strategy": "bm25", "rrf_k0": 10}
    client.patch("/api/v1/settings", json={"retrieval": changed})
    after = client.get("/api/v1/settings").json()
    assert after["retrieval"]["rrf_k0"] == 10
    assert after["chunking"] == before["chunking"]
    assert client.patch("/api/v1/settings", json={"llm_api_key": "x"}).status_code == 422
    bad = {"chunking": {"size": 100, "overlap": 90}}
    assert client.patch("/api/v1/settings", json=bad).status_code == 422


def test_citations_survive_reindexing(client, session_id, video_id, llm):
    from app import worker

    llm(cite("slope", "following the slope downhill"))
    before = send(client, session_id).json()["answer"]["citations"]
    client.patch(
        "/api/v1/settings", json={"chunking": {"strategy": "fixed", "size": 30, "overlap": 5}}
    )
    client.post(f"/api/v1/videos/{video_id}/reindex")
    worker.run_once()
    after = client.get(f"/api/v1/sessions/{session_id}/messages").json()[1]["citations"]
    assert after == before


def test_unknown_or_unready_videos(client, video_id):
    assert client.post("/api/v1/sessions", json={"video_ids": [999]}).status_code == 404
    assert client.post("/api/v1/sessions", json={"video_ids": []}).status_code == 422
    new = client.post("/api/v1/videos", json={"url": "bbbbbbbbbbb"}).json()["id"]
    response = client.post("/api/v1/search", json={"query": "x", "video_ids": [video_id, new]})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "not_ready"


def test_delete_session(client, session_id):
    assert client.delete(f"/api/v1/sessions/{session_id}").status_code == 204
    assert client.get(f"/api/v1/sessions/{session_id}/messages").status_code == 404
