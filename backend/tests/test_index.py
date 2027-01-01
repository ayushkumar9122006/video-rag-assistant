import os

import numpy as np
import pytest

from app.embeddings.base import TextTooLong, check_vectors, windows
from app.embeddings.sentence_transformer import get_embedder
from app.retrieval.faiss_index import IndexCorrupt, VectorIndex
from tests.fakes import FakeEmbedder


def unit(*rows):
    m = np.array(rows, dtype=np.float32)
    return m / np.linalg.norm(m, axis=1, keepdims=True)


@pytest.fixture
def index():
    result = VectorIndex(2)
    result.add([900, 7, 55], unit([1, 0], [0, 1], [1, 1]))
    return result


def test_search_returns_database_ids(index):
    hits = index.search(unit([1, 0.1])[0], 2)
    assert [i for i, _ in hits] == [900, 55]
    assert hits[0][1] == pytest.approx(0.995, abs=1e-3)
    assert len(index.search(unit([1, 0])[0], 50)) == 3


def test_update_and_remove(index):
    assert index.remove([900]) == 1
    index.add([901], unit([1, 0]))
    assert index.search(unit([1, 0])[0], 1)[0][0] == 901
    assert sorted(index.ids()) == [7, 55, 901]


def test_save_and_load(index, tmp_path):
    path = tmp_path / "a" / "i.faiss"
    checksum = index.save(path)
    loaded = VectorIndex.load(path, checksum)
    query = unit([0.3, 1])[0]
    assert loaded.search(query, 3) == index.search(query, 3)
    assert os.listdir(path.parent) == ["i.faiss"]


def test_damage_is_detected(index, tmp_path):
    path = tmp_path / "i.faiss"
    checksum = index.save(path)
    path.write_bytes(path.read_bytes()[:-4] + b"oops")
    with pytest.raises(IndexCorrupt):
        VectorIndex.load(path, checksum)
    with pytest.raises(IndexCorrupt):
        VectorIndex.load(tmp_path / "missing", checksum)


def test_invalid_vectors_are_rejected(index):
    with pytest.raises(ValueError):
        index.add([1], unit([1, 0, 0]))
    with pytest.raises(ValueError):
        index.add([7], unit([1, 0]))
    with pytest.raises(ValueError):
        index.add([1], np.array([[3, 4]], dtype=np.float32))
    with pytest.raises(ValueError):
        check_vectors(np.array([[np.nan, 0]], dtype=np.float32), 1, 2)
    assert VectorIndex(2).search(unit([1, 0])[0], 3) == []


def test_windows_cover_the_text_within_the_limit():
    model = FakeEmbedder()
    text = " ".join(f"w{i}" for i in range(100))
    pieces = windows(model, text, 40, 10)
    assert all(len(model.offsets(p)) <= 40 for p in pieces)
    assert {w for p in pieces for w in p.split()} == set(text.split())
    assert windows(model, "short", 40, 10) == ["short"]


@pytest.mark.models
def test_real_model():
    model = get_embedder("sentence-transformers/all-MiniLM-L6-v2")
    assert (model.dimension, model.max_tokens) == (384, 254)
    assert len(model.revision) == 40
    long = "gradient descent " * 300
    with pytest.raises(TextTooLong):
        model.embed_documents([long])
    pieces = windows(model, long, model.max_tokens, 50)
    assert model.embed_documents(pieces).shape == (len(pieces), 384)
    car, cost = model.embed_documents(["The automobile is fast.", "Minimise the cost function."])
    query = model.embed_query("quick car")
    assert query @ car > query @ cost
