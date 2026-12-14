"""Text embedding with e5-small-v2 (384-d, unit-length vectors).

e5 is asymmetric: job requirements are embedded as passages ("passage: ..."),
resume bullets as queries ("query: ..."). Needs the `core[embed]` extra (torch);
the import is deferred so code that only uses the helpers doesn't pay for it.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING, Protocol

import numpy as np

if TYPE_CHECKING:
    from numpy.typing import NDArray

MODEL_NAME = "intfloat/e5-small-v2"
DIM = 384
BATCH_SIZE = 64


class _Model(Protocol):
    def encode(self, sentences: list[str], **kwargs: object) -> NDArray[np.float32]: ...


class Embedder:
    """Loads the model on first use; one instance per process is enough."""

    def __init__(self, model_name: str = MODEL_NAME, model: _Model | None = None) -> None:
        self.model_name = model_name
        self._model = model

    @property
    def model(self) -> _Model:
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(self.model_name, device="cpu")
        return self._model

    def embed_passages(self, texts: Sequence[str]) -> NDArray[np.float32]:
        return self._encode([f"passage: {t}" for t in texts])

    def embed_queries(self, texts: Sequence[str]) -> NDArray[np.float32]:
        return self._encode([f"query: {t}" for t in texts])

    def _encode(self, texts: list[str]) -> NDArray[np.float32]:
        if not texts:
            return np.zeros((0, DIM), dtype=np.float32)
        vectors = self.model.encode(
            texts,
            batch_size=BATCH_SIZE,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        return np.asarray(vectors, dtype=np.float32)


def normalized_mean(vectors: NDArray[np.float32]) -> NDArray[np.float32]:
    """Mean of unit vectors, scaled back to unit length (the job/resume vector)."""
    if len(vectors) == 0:
        raise ValueError("need at least one vector")
    mean = np.asarray(vectors, dtype=np.float32).mean(axis=0)
    norm = float(np.linalg.norm(mean))
    if norm == 0.0:
        raise ValueError("vectors cancel out; mean has zero length")
    return (mean / norm).astype(np.float32)
