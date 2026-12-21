import json
from importlib.resources import files

from core.coverage import _means
from core.embedding import MODEL_NAME
from core.models import VECTOR_DIM


def test_committed_means_fit_the_current_model():
    data = json.loads((files("core") / "data" / "centering.json").read_text("utf-8"))
    assert data["model"] == MODEL_NAME  # else run `worker build-centering`
    assert [m.shape for m in _means()] == [(VECTOR_DIM,), (VECTOR_DIM,)]
