import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from app.chunking.chunkers import ChunkConfig, chunk_document, covers
from app.preprocessing.document import Span, TranscriptDocument
from app.preprocessing.text import terms, topics
from app.preprocessing.types import Segment
from tests.fakes import FakeEmbedder

STRATEGIES = ["fixed", "sentence", "semantic"]


def doc(*texts, step=2.0, duration=2.0):
    return TranscriptDocument([Segment(t, i * step, duration) for i, t in enumerate(texts)])


def sentences(document):
    return [document.text[s.start : s.end] for s in document.sentences()]


def test_sentences_span_segments_and_keep_technical_text():
    document = doc(
        "The learning rate is 0.01, e.g.", "for Adam. The row is 1 1 0 0.", "Entropy is zero!"
    )
    assert sentences(document) == [
        "The learning rate is 0.01, e.g. for Adam.",
        "The row is 1 1 0 0.",
        "Entropy is zero!",
    ]


def test_unpunctuated_captions_split_at_pauses():
    document = TranscriptDocument(
        [
            Segment("so today we look at how", 0, 2),
            Segment("networks learn", 2, 2),
            Segment("first we need a cost", 9, 2),
        ]
    )
    assert sentences(document) == ["so today we look at how networks learn", "first we need a cost"]


def test_unpunctuated_speech_without_pauses_is_bounded():
    document = doc(*["one two three four five"] * 40)
    assert max(len(s.split()) for s in sentences(document)) <= 65


def test_non_speech_is_left_out_but_segment_numbers_stay_true():
    document = doc("[Music]", "Hello  there\nfriend.", "(applause)", "Bye.")
    assert document.text == "Hello there friend. Bye."
    assert document.segment_range(Span(0, 5)) == (1, 1)
    assert document.time_range(Span(0, len(document.text))) == (2.0, 8.0)


@pytest.mark.parametrize("bad", [Span(0, 0), Span(-1, 3), Span(0, 999)])
def test_invalid_span(bad):
    with pytest.raises(ValueError):
        doc("hello").segment_range(bad)


def test_fixed_chunks_have_the_requested_size_and_overlap():
    document = doc(*[f"w{i}" for i in range(100)])
    spans = chunk_document(document, ChunkConfig(size=40, overlap=10), FakeEmbedder())
    texts = [document.text[s.start : s.end].split() for s in spans]
    assert [len(t) for t in texts] == [40, 40, 40]
    assert texts[0][-10:] == texts[1][:10]
    # Segment i covers seconds 2i to 2i + 2.
    assert document.time_range(spans[1]) == (60.0, 140.0)


def test_sentence_chunks_never_cut_a_sentence():
    document = doc(*[f"Sentence number {i} is right here." for i in range(30)])
    spans = chunk_document(
        document, ChunkConfig(strategy="sentence", size=30, overlap=8), FakeEmbedder()
    )
    assert len(spans) > 3
    assert all(document.text[s.start : s.end].endswith(".") for s in spans)
    assert all(document.text[s.start :].startswith("Sentence") for s in spans)


def test_overlap_never_produces_a_chunk_inside_the_previous_one():
    document = doc("Aa bb cc dd ee ff gg hh ii.", "Jj kk ll.", "x " * 17 + "end.")
    config = ChunkConfig(strategy="sentence", size=20, overlap=5)
    assert covers(document, chunk_document(document, config, FakeEmbedder()))


def test_semantic_chunks_split_where_the_topic_changes():
    cats = [f"Cats purr and cats chase mice daily, cats sleep {i}." for i in range(6)]
    maths = [f"Matrix determinant scales area, matrix determinant sign {i}." for i in range(6)]
    document = doc(*cats, *maths)
    config = ChunkConfig(strategy="semantic", size=200, min_size=20, breakpoint_percentile=90)
    spans = chunk_document(document, config, FakeEmbedder(), FakeEmbedder())
    assert document.text.index("Matrix") in [s.start for s in spans]


def test_semantic_needs_an_embedder():
    with pytest.raises(ValueError):
        chunk_document(doc("a b"), ChunkConfig(strategy="semantic"), FakeEmbedder())


def test_config_rejects_large_overlap():
    with pytest.raises(ValueError):
        ChunkConfig(size=100, overlap=80)


word = st.text(alphabet="abcXYZ019.,?!'é+^", min_size=1, max_size=9)
segment = st.tuples(
    st.lists(word, min_size=0, max_size=12).map(" ".join),
    st.floats(0, 5, allow_nan=False),
    st.floats(0, 5, allow_nan=False),
)


@settings(max_examples=60, deadline=None)
@given(
    st.lists(segment, min_size=1, max_size=40),
    st.sampled_from(STRATEGIES),
    st.integers(20, 60),
    st.integers(0, 10),
)
def test_every_chunker_keeps_all_text_and_true_times(raw, strategy, size, overlap):
    clock, segments = 0.0, []
    for text, gap, duration in raw:
        clock += gap
        segments.append(Segment(text, clock, duration))
        clock += duration
    document = TranscriptDocument(segments)
    model = FakeEmbedder()
    config = ChunkConfig(strategy=strategy, size=size, overlap=overlap, min_size=10)
    spans = chunk_document(document, config, model, model)

    assert covers(document, spans)
    for span in spans:
        text = document.text[span.start : span.end]
        assert text == text.strip()
        # One word can exceed the limit alone; otherwise the limit holds.
        assert len(model.offsets(text)) <= size or " " not in text
        first, last = document.segment_range(span)
        start, end = document.time_range(span)
        assert start == segments[first].start
        assert end >= start
        inside = " ".join(
            " ".join(s.text.split()) for s in segments[first : last + 1] if s.text.strip()
        )
        assert text in inside


def test_terms_keep_technical_tokens():
    assert terms("What is the C++ rate 0.01 for x^2?") == ["c++", "rate", "0.01", "x^2"]
    assert terms("the of and") == []


def test_topics_prefer_distinctive_words():
    labels = topics(["network gradient gradient", "network matrix matrix"], count=1)
    assert labels == ["gradient", "matrix"]
