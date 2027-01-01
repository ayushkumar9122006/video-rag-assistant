"""The scoring of answers, with fake models."""

import json
from types import SimpleNamespace

import pytest

from app.config import get_settings
from app.evaluation import answers
from app.evaluation.dataset import LabelledSpan, Question
from app.evaluation.experiments import compare
from app.evaluation.metrics import Moment
from app.retrieval.engine import retrieve
from app.retrieval.types import RetrievalConfig
from tests.fakes import FakeEmbedder, FakeLLM, FakeReranker, make_video

LECTURE = make_video(1, ["the slope tells you where to step", "the rate is the step size"], 1)


class FakeCorpus:
    embedder = FakeEmbedder()
    number = {"aaaaaaaaaaa": 1}
    titles = {1: "Nets"}
    lectures = [SimpleNamespace(youtube_id="aaaaaaaaaaa")]

    def search(self, question, config, reranker, *, whole_split, query):
        return retrieve([LECTURE], query, config, embedder=self.embedder, reranker=reranker)

    def moment(self, p):
        return Moment("aaaaaaaaaaa", p.start, p.end)


def question(answerable=True):
    return Question(
        id="q1",
        split="dev",
        category="factual" if answerable else "unanswerable",
        question="Where does the slope tell you to step?",
        answerable=answerable,
        expected_answer="Downhill." if answerable else None,
        videos=["aaaaaaaaaaa"],
        spans=[LabelledSpan(video_id="aaaaaaaaaaa", start=0, end=5)] if answerable else [],
    )


def draft(*quotes):
    return {
        "answerable": True,
        "claims": [
            {"text": f"Claim {i}.", "evidence": [{"source_id": "S1", "quote": q}]}
            for i, q in enumerate(quotes)
        ],
        "not_covered": None,
    }


@pytest.fixture(autouse=True)
def _fake_reranker(monkeypatch):
    monkeypatch.setattr(answers, "get_reranker", lambda _: FakeReranker())


def score(llm, variant, q=None):
    config = RetrievalConfig(strategy="vector", min_cosine=None)
    return answers.score_answer(FakeCorpus(), q or question(), variant, config, llm)


def test_an_invented_quote_lowers_evidence_support_when_checks_are_off():
    llm = FakeLLM(
        draft("slope tells you where", "this was never said at all"),
        {
            "supported": [True, False],
            "correctness": 0.5,
            "implied_questions": ["Where does the slope tell you to step?"] * 3,
        },
    )
    row, _ = score(llm, "grounded prompt")
    assert row["evidence_support"] == 0.5
    assert row["faithfulness"] == 0.5
    assert row["correctness"] == 0.5
    assert row["answer_relevance"] == pytest.approx(1)
    assert row["timestamp_accuracy"] == 1
    assert row["answered_answerable"] == 1
    assert row["input_tokens"] == 100  # the judge is not counted


def test_declining_is_right_only_for_unanswerable_questions():
    reply = {"answerable": False, "claims": [], "not_covered": None}
    row, _ = score(FakeLLM(reply), "grounded with checks", question(False))
    assert row["declined_unanswerable"] == 1 and "faithfulness" not in row
    row, _ = score(FakeLLM(reply), "grounded with checks")
    assert row["answered_answerable"] == 0 and "declined_unanswerable" not in row


def test_replies_are_saved_so_a_run_can_continue(tmp_path):
    path = tmp_path / "cache.jsonl"
    inner = FakeLLM({"a": 1})
    messages = [{"role": "user", "content": "x"}]
    first = answers.PacedLLM(inner, 6000, path).complete(messages, {}, 10)
    again = answers.PacedLLM(FakeLLM(), 6000, path).complete(messages, {}, 10)
    assert again == first and json.loads(first.text) == {"a": 1}


def test_sample_keeps_every_unanswerable_question_and_balances_the_rest():
    pool = [
        question(answerable).model_copy(update={"id": f"{category}{i}", "category": category})
        for category, answerable, n in [
            ("factual", True, 20),
            ("mathematical", True, 3),
            ("unanswerable", False, 4),
        ]
        for i in range(n)
    ]
    picked = [q.category for q in answers.sample(pool, 8)]
    assert picked.count("unanswerable") == 4
    assert picked.count("mathematical") == 3 and picked.count("factual") == 5
    assert answers.sample(pool, 8) == answers.sample(pool, 8)


def test_cost_uses_listed_prices(monkeypatch):
    usage = answers.Usage(input_tokens=1_000_000, output_tokens=1_000_000)
    assert answers.cost(usage) == pytest.approx(2.8)
    monkeypatch.setattr(get_settings(), "llm_model", "unknown")
    assert answers.cost(usage) is None


def test_comparison_is_inconclusive_when_the_interval_touches_zero():
    cluster = {str(i): str(i) for i in range(10)}
    rows = {
        "base": {q: {"mrr": 0.0} for q in cluster},
        "better": {q: {"mrr": 1.0} for q in cluster},
        "same": {q: {"mrr": 0.0} for q in cluster},
    }
    better, same = compare(rows, "base", ["mrr"], cluster)
    assert better["conclusive"] and better["difference"] == 1
    assert not same["conclusive"]
