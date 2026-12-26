"""Study material: checks on model output, and the flow through the API and worker."""

import pytest
from sqlalchemy import text

from app import worker
from app.database.models import Video
from app.education import generate as g
from app.education.schemas import SourceRef
from app.llm.base import InvalidOutput
from app.preprocessing.document import TranscriptDocument
from app.preprocessing.types import Segment
from tests.fakes import FakeLLM

A = [f"Alpha lecture sentence {i} explains gradients well." for i in range(40)]
B = [f"Beta lecture sentence {i} explains matrices well." for i in range(40)]


def lecture(video_id, lines, title="T"):
    return g.Lecture(
        video_id,
        title,
        TranscriptDocument([Segment(t, i * 10.0, 10.0) for i, t in enumerate(lines)]),
    )


ONE = [lecture(1, A)]
TWO = [lecture(1, A, "Alpha"), lecture(2, B, "Beta")]


def point(*ids, text="A point."):
    return {"text": text, "source_ids": list(ids)}


def summary(*ids):
    return {
        "overview": point(ids[0]),
        "sections": [{"heading": "H", "points": [point(i) for i in ids]}],
    }


def question(quote, source="S1", **kw):
    return {
        "topic": "t",
        "question": "Which?",
        "options": ["right", "b", "c", "d"],
        "correct_index": 0,
        "explanation": "Because.",
        "evidence": {"source_id": source, "quote": quote},
    } | kw


def labels_for(lectures, video_id):
    return [s.label for s in g.build_sources(lectures) if s.video_id == video_id]


def test_sources_are_short_complete_and_belong_to_one_video():
    sources = g.build_sources(TWO)
    assert all(len(s.text) <= g.SOURCE_CHARS for s in sources)
    assert " ".join(s.text for s in sources if s.video_id == 1) == " ".join(A)
    assert not any("Beta" in s.text for s in sources if s.video_id == 1)
    assert [s.label for s in sources] == [f"S{i}" for i in range(1, len(sources) + 1)]


def test_summary_times_come_from_the_transcript():
    result, usage = g.make_summary(FakeLLM(summary("S2")), ONE, "short")
    source = g.build_sources(ONE)[1]
    assert result.sections[0].points[0].sources == [
        SourceRef(video_id=1, quote=source.text, start_s=source.start, end_s=source.end)
    ]
    assert source.start > 0
    assert usage.calls == 1


@pytest.mark.parametrize(
    "bad",
    [
        summary("S999"),
        {"overview": point("S1"), "sections": []},
        {"overview": point(), "sections": [{"heading": "H", "points": [point("S1")]}]},
    ],
)
def test_unsupported_summary_is_rejected(bad):
    with pytest.raises(InvalidOutput):
        g.make_summary(FakeLLM(bad, bad), ONE, "short")


def test_combined_summary_must_use_every_video():
    first, second = labels_for(TWO, 1)[0], labels_for(TWO, 2)[0]
    llm = FakeLLM(summary(first), summary(first, second))
    result, _ = g.make_summary(llm, TWO, "detailed")
    assert "V2" in llm.prompts[1][-1]["content"]
    assert {s.video_id for p in result.sections[0].points for s in p.sources} == {1, 2}


def test_long_lecture_is_summarised_in_parts_and_keeps_its_sources(monkeypatch):
    monkeypatch.setattr(g, "split", lambda s, limit=0: [s[:2], s[2:]])
    llm = FakeLLM(summary("S1"), summary("S3"), summary("S1", "S3"))
    result, _ = g.make_summary(llm, ONE, "short")
    assert "[S3] A point." in llm.prompts[2][1]["content"]
    assert [p.sources[0].start_s > 0 for p in result.sections[0].points] == [False, True]


def test_split_keeps_order_and_limit():
    sources = g.build_sources(ONE)
    parts = g.split(sources, 1500)
    assert len(parts) > 1
    assert [s for p in parts for s in p] == sources
    assert all(sum(len(s.text) for s in p) <= 1500 for p in parts)


def test_section_summary_is_in_lecture_order():
    draft = {
        "overview": point("S1"),
        "sections": [
            {"heading": "late", "points": [point("S3")]},
            {"heading": "early", "points": [point("S1")]},
        ],
    }
    result, _ = g.make_summary(FakeLLM(draft), ONE, "sections")
    assert [s.heading for s in result.sections] == ["early", "late"]


def test_notes_merge_parts_without_repeating_definitions(monkeypatch):
    monkeypatch.setattr(g, "split", lambda s, limit=0: [s[:2], s[2:]])

    def part(label):
        return {
            "topics": [{"heading": label, "points": [point(label)]}],
            "definitions": [{"term": "Gradient", "text": "x", "source_ids": [label]}],
            "formulas": [],
            "examples": [],
            "applications": [],
        }

    notes, _ = g.make_notes(FakeLLM(part("S1"), part("S3")), ONE)
    assert [t.heading for t in notes.topics] == ["S1", "S3"]
    assert len(notes.definitions) == 1


def test_part_cannot_cite_a_source_it_was_not_shown(monkeypatch):
    monkeypatch.setattr(g, "split", lambda s, limit=0: [s[:2], s[2:]])
    with pytest.raises(InvalidOutput):
        g.make_summary(FakeLLM(summary("S3"), summary("S3")), ONE, "short")


def test_comparison_view_may_only_cite_its_own_video():
    one, two = labels_for(TWO, 1)[0], labels_for(TWO, 2)[0]

    def draft(second_source):
        return {
            "overview": point(one),
            "aspects": [
                {
                    "aspect": "Topic",
                    "views": [
                        {"video": "V1", "text": "a", "source_ids": [one]},
                        {"video": "V2", "text": "b", "source_ids": [second_source]},
                    ],
                }
            ],
        }

    llm = FakeLLM(draft(one), draft(two))
    result, _ = g.make_comparison(llm, TWO)
    assert "does not belong to V2" in llm.prompts[1][-1]["content"]
    assert [(v.video_id, v.sources[0].video_id) for v in result.aspects[0].views] == [
        (1, 1),
        (2, 2),
    ]


def test_quiz_is_shuffled_and_cites_the_exact_moment():
    quiz, _ = g.make_quiz(FakeLLM({"questions": [question(A[3])]}), ONE, 1, "easy", seed=1)
    [q] = quiz.questions
    assert q.options[q.correct_index] == "right"
    assert sorted(q.options) == ["b", "c", "d", "right"]
    assert (q.source.start_s, q.source.end_s) == (30.0, 40.0)
    positions = {
        g.make_quiz(FakeLLM({"questions": [question(A[3])]}), ONE, 1, "easy", seed=s)[0]
        .questions[0]
        .correct_index
        for s in range(20)
    }
    assert len(positions) > 1


@pytest.mark.parametrize(
    "broken",
    [
        {"options": ["a", "a", "b", "c"]},
        {"options": ["a", "b", "c"]},
        {"correct_index": 4},
        {"correct_index": -1},
        {"explanation": " "},
        {"evidence": {"source_id": "S99", "quote": A[3]}},
        {"evidence": {"source_id": "S1", "quote": "words that nobody ever said here"}},
    ],
)
def test_bad_question_is_rejected(broken):
    bad = {"questions": [question(A[3], **broken)]}
    with pytest.raises(InvalidOutput):
        g.make_quiz(FakeLLM(bad, bad), ONE, 1, "easy")


def test_quiz_has_the_requested_number_of_questions_from_every_video():
    two = labels_for(TWO, 2)[0]
    llm = FakeLLM(
        {"questions": [question(A[0]), question(A[1], question="Second?")]},
        {"questions": [question(B[0], source=two)]},
    )
    quiz, _ = g.make_quiz(llm, TWO, 3, "medium")
    assert [q.source.video_id for q in quiz.questions] == [1, 1, 2]


# API


@pytest.fixture
def video_id(add_video):
    return add_video("aircAruvnKk", "Alpha", A)


def create(client, **body):
    return client.post("/api/v1/materials", json=body)


def test_summary_flow(client, video_id, llm):
    llm(summary("S1"))
    created = create(client, kind="summary", video_ids=[video_id]).json()
    assert (created["status"], created["options"]) == ("pending", {"style": "short"})
    worker.run_once()
    material = client.get(f"/api/v1/materials/{created['id']}").json()
    assert material["status"] == "ready"
    assert material["content"]["kind"] == "summary"
    assert material["videos"][0]["youtube_id"] == "aircAruvnKk"
    listed = client.get("/api/v1/materials", params={"kind": "summary", "video_id": video_id})
    assert len(listed.json()) == 1
    assert client.get("/api/v1/materials", params={"kind": "quiz"}).json() == []


def test_quiz_answers_are_hidden_until_submitted(client, video_id, llm):
    llm({"questions": [question(A[0]), question(A[1], question="Second?")]})
    mid = create(client, kind="quiz", video_ids=[video_id], question_count=2).json()["id"]
    worker.run_once()
    response = client.get(f"/api/v1/materials/{mid}")
    assert "correct_index" not in response.text
    assert "Because." not in response.text
    questions = response.json()["content"]["questions"]
    right = questions[0]["options"].index("right")

    result = client.post(
        f"/api/v1/materials/{mid}/attempts", json={"answers": [right, None]}
    ).json()
    assert (result["score"], result["total"]) == (1, 2)
    assert [r["is_correct"] for r in result["results"]] == [True, False]
    assert result["results"][1]["source"]["start_s"] == 10.0
    assert client.get(f"/api/v1/materials/{mid}/attempts").json()[0]["score"] == 1
    for answers in ([0], [0, 9]):
        bad = client.post(f"/api/v1/materials/{mid}/attempts", json={"answers": answers})
        assert bad.status_code == 422


def test_failure_is_shown_and_can_be_retried(client, db, video_id, llm):
    fake = llm(*["nonsense"] * 6)
    mid = create(client, kind="notes", video_ids=[video_id]).json()["id"]
    for _ in range(3):  # unusable output counts as temporary, so the job tries again later
        assert worker.run_once()
        with db() as s:
            s.execute(text("UPDATE jobs SET run_after = now() WHERE status = 'queued'"))
    assert len(fake.prompts) == 6
    material = client.get(f"/api/v1/materials/{mid}").json()
    assert material["status"] == "failed"
    assert "unusable" in material["error_message"]
    assert client.post(f"/api/v1/materials/{mid}/retry").status_code == 202
    assert client.get(f"/api/v1/materials/{mid}").json()["status"] == "pending"
    assert client.post(f"/api/v1/materials/{mid}/retry").status_code == 409


def test_material_errors(client, db, video_id, llm):
    assert create(client, kind="summary", video_ids=[video_id]).status_code == 503  # no key
    llm()
    assert create(client, kind="comparison", video_ids=[video_id]).status_code == 422
    assert create(client, kind="summary", video_ids=[999]).status_code == 404
    with db() as s:
        s.get(Video, video_id).status = "processing"
    assert create(client, kind="summary", video_ids=[video_id]).status_code == 409


def test_collections(client, add_video):
    a, b = add_video("aircAruvnKk", "Alpha", A), add_video("bbbbbbbbbbb", "Beta", B)
    made = client.post("/api/v1/collections", json={"name": "Maths", "video_ids": [b, a]}).json()
    assert made["video_ids"] == [b, a]
    url = f"/api/v1/collections/{made['id']}"
    changed = client.put(url, json={"name": "Algebra", "video_ids": [b]}).json()
    assert (changed["name"], changed["video_ids"]) == ("Algebra", [b])
    assert client.put(url, json={"name": "x", "video_ids": [999]}).status_code == 404
    client.delete(f"/api/v1/videos/{b}")
    assert client.get("/api/v1/collections").json()[0]["video_ids"] == []
    assert client.delete(url).status_code == 204
    assert client.get(f"/api/v1/videos/{a}").status_code == 200


def test_notes_outlive_their_video(client, video_id):
    body = {"title": "Idea", "body": "**x**", "video_id": video_id, "start_s": 12.5}
    note = client.post("/api/v1/notes", json=body).json()
    assert note["start_s"] == 12.5
    url = f"/api/v1/notes/{note['id']}"
    assert client.put(url, json=body | {"title": "Better"}).json()["title"] == "Better"
    client.delete(f"/api/v1/videos/{video_id}")
    [kept] = client.get("/api/v1/notes").json()
    assert (kept["title"], kept["video_id"]) == ("Better", None)
    assert client.delete(url).status_code == 204
    assert client.get("/api/v1/notes").json() == []
