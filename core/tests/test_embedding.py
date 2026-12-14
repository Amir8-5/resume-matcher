import numpy as np
import pytest

from core.embedding import DIM, Embedder, normalized_mean


class FakeModel:
    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def encode(self, sentences, **kwargs):
        self.calls.append(list(sentences))
        assert kwargs["normalize_embeddings"] is True
        out = np.zeros((len(sentences), DIM), dtype=np.float64)
        out[:, 0] = 1.0
        return out


def test_passages_and_queries_get_e5_prefixes():
    model = FakeModel()
    embedder = Embedder(model=model)

    passages = embedder.embed_passages(["Python", "SQL"])
    embedder.embed_queries(["Built an API"])

    assert model.calls == [["passage: Python", "passage: SQL"], ["query: Built an API"]]
    assert passages.shape == (2, DIM)
    assert passages.dtype == np.float32


def test_empty_input_skips_the_model():
    model = FakeModel()
    result = Embedder(model=model).embed_passages([])

    assert result.shape == (0, DIM)
    assert model.calls == []


def test_normalized_mean_is_unit_length():
    vectors = np.array([[1.0, 0.0], [0.0, 1.0]], dtype=np.float32)

    mean = normalized_mean(vectors)

    assert np.allclose(mean, [2**-0.5, 2**-0.5])
    assert mean.dtype == np.float32


def test_normalized_mean_rejects_empty_and_cancelling_vectors():
    with pytest.raises(ValueError):
        normalized_mean(np.zeros((0, 2), dtype=np.float32))
    with pytest.raises(ValueError):
        normalized_mean(np.array([[1.0, 0.0], [-1.0, 0.0]], dtype=np.float32))
