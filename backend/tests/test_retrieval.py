import pytest

from app.retrieval.engine import has_evidence, retrieve
from app.retrieval.reranker import get_reranker
from app.retrieval.search import (
    KeywordIndex,
    dense_search,
    order_by_score,
    reciprocal_rank_fusion,
)
from app.retrieval.types import RetrievalConfig, VideoIndex
from tests.fakes import FakeEmbedder, FakeReranker, make_video

CARS = make_video(
    1,
    [
        "The car engine burns fuel quickly.",
        "Wheels roll along the road surface.",
        "Adam uses a rate of 0.01 here.",
    ],
    10,
)
MATHS = make_video(
    2,
    [
        "The gradient points uphill always.",
        "A matrix determinant scales area.",
        "The engine metaphor describes learning.",
    ],
    20,
)
BOTH = [CARS, MATHS]


def run(query, videos=BOTH, reranker=None, **config):
    return retrieve(
        videos,
        query,
        RetrievalConfig(**config),
        embedder=FakeEmbedder(),
        reranker=reranker or FakeReranker(),
    )


def ids(result):
    return [h.passage.chunk_id for h in result.hits]


def test_rrf_formula():
    fused = dict(reciprocal_rank_fusion([["a", "b"], ["b", "c"]], k0=60))
    assert fused["a"] == pytest.approx(1 / 61)
    assert fused["b"] == pytest.approx(1 / 62 + 1 / 61)
    assert fused["c"] == pytest.approx(1 / 62)
    assert list(fused) == ["b", "a", "c"]


def test_rrf_constant_changes_the_balance():
    # "x" is first once; "y" is third twice.
    rankings = [["x", "p", "y"], ["q", "r", "y"]]
    assert reciprocal_rank_fusion(rankings, k0=1)[0][0] != "y"
    assert reciprocal_rank_fusion(rankings, k0=60)[0][0] == "y"


def test_rrf_edge_cases():
    assert reciprocal_rank_fusion([]) == []
    assert reciprocal_rank_fusion([[], []]) == []
    with pytest.raises(ValueError):
        reciprocal_rank_fusion([["a", "a"]])


def test_dense_finds_synonyms_and_bm25_finds_exact_terms():
    assert ids(run("automobile", strategy="vector"))[0] == 10
    assert ids(run("automobile", strategy="bm25")) == []
    assert ids(run("0.01", strategy="bm25")) == [12]


def test_dense_scores_a_passage_by_its_best_window():
    model = FakeEmbedder()
    # The first passage also owns a second window, about something else.
    CARS.vectors.add([5000], model.embed_documents(["quantum tunnelling"]))
    video = VideoIndex(1, CARS.passages, CARS.vectors, {**CARS.owners, 5000: 0})
    try:
        ranked = dense_search([video], model.embed_query("quantum"), 3)
        assert ranked[0][0].chunk_id == 10
        assert len({p.chunk_id for p, _ in ranked}) == 3
    finally:
        CARS.vectors.remove([5000])


def test_keyword_index_handles_stopwords_and_silence():
    index = KeywordIndex(BOTH)
    assert index.search("what is the", 5) == []
    assert KeywordIndex([]).search("car", 5) == []


def test_strategies_record_their_stages():
    expected = {
        "vector": {"vector"},
        "bm25": {"bm25"},
        "hybrid": {"vector", "bm25", "rrf"},
        "hybrid_reranked": {"vector", "bm25", "rrf", "rerank"},
    }
    for strategy, stages in expected.items():
        result = run("gradient points uphill", strategy=strategy)
        assert set(result.hits[0].stages) == stages, strategy
        assert result.hits[0].passage.chunk_id == 20
        assert "total" in result.timings_ms


def test_reranker_scores_only_its_candidates_and_decides_the_order():
    class Reverse(FakeReranker):
        def score(self, query, texts):
            super().score(query, texts)
            return [float(i) for i in range(len(texts))]

    reranker = Reverse()
    hybrid = ids(run("engine", strategy="hybrid", top_k=3))
    reranked = ids(
        run("engine", strategy="hybrid_reranked", reranker=reranker, rerank_k=3, top_k=3)
    )
    assert len(reranker.calls[0][1]) == 3
    assert reranked == hybrid[::-1]


def test_invalid_rerank_scores_are_rejected():
    with pytest.raises(ValueError):
        order_by_score(CARS.passages, [1.0])
    with pytest.raises(ValueError):
        order_by_score(CARS.passages[:1], [float("nan")])


@pytest.mark.parametrize("strategy", ["vector", "bm25", "hybrid", "hybrid_reranked"])
def test_only_selected_videos_are_searched(strategy):
    result = run("engine gradient matrix", videos=[CARS], strategy=strategy)
    assert {h.passage.video_id for h in result.hits} == {1}


def test_top_k_and_repeatability():
    assert len(run("engine", top_k=2).hits) == 2
    assert ids(run("engine")) == ids(run("engine"))


@pytest.mark.parametrize("strategy", ["vector", "hybrid", "hybrid_reranked"])
def test_balancing_keeps_a_place_for_each_video(strategy):
    query = "car engine fuel wheels road rate"
    assert {h.passage.video_id for h in run(query, strategy=strategy, top_k=2).hits} == {1}
    balanced = run(query, strategy=strategy, top_k=2, min_per_video=1)
    assert {h.passage.video_id for h in balanced.hits} == {1, 2}
    assert len(balanced.hits) == 2


def test_evidence_thresholds():
    config = RetrievalConfig(min_rerank_score=0.0)
    assert has_evidence(run("matrix determinant"), config)
    assert not has_evidence(run("photosynthesis chlorophyll"), config)
    vector = RetrievalConfig(strategy="vector", min_cosine=0.3)
    assert not has_evidence(run("photosynthesis", strategy="vector"), vector)
    assert not has_evidence(
        run("photosynthesis", strategy="bm25"), RetrievalConfig(strategy="bm25")
    )


@pytest.mark.models
def test_real_reranker():
    model = get_reranker("cross-encoder/ms-marco-MiniLM-L-6-v2")
    good, bad = model.score(
        "what is gradient descent", ["Gradient descent minimises a cost.", "I like cake."]
    )
    assert good > 0 > bad
    assert model.score("q", []) == []
