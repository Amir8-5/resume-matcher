import json
from datetime import UTC, datetime

import numpy as np
import pytest

from core.models import VECTOR_DIM, Company, Job, JobChunk
from worker.coverage.centering import build_centering


class FakeEmbedder:
    def embed_queries(self, texts):
        return np.full((len(texts), VECTOR_DIM), 0.5, dtype=np.float32)


def test_writes_means_and_counts_repeated_requirements_once(db_session, tmp_path):
    company = Company(name="Acme", source="greenhouse", board_token="acme")
    job = Job(
        company=company,
        source="greenhouse",
        external_id="1",
        title="Engineer",
        url="https://example.com/1",
        content_hash="h",
        posted_at=datetime(2026, 12, 1, tzinfo=UTC),
    )
    texts = [("Python", 1.0), ("Python", 1.0), ("SQL", 0.0)]
    job.chunks = [
        JobChunk(position=i, text=t, kind="must", weight=1.0, embedding=[v] * VECTOR_DIM)
        for i, (t, v) in enumerate(texts)
    ]
    db_session.add_all([company, job])
    db_session.flush()

    out = tmp_path / "data" / "centering.json"
    assert build_centering(db_session, FakeEmbedder(), out) == 2
    data = json.loads(out.read_text("utf-8"))
    assert data["passage_mean"] == [0.5] * VECTOR_DIM
    assert data["query_mean"] == [0.5] * VECTOR_DIM


def test_needs_embedded_jobs(db_session, tmp_path):
    with pytest.raises(ValueError, match="embed-jobs"):
        build_centering(db_session, FakeEmbedder(), tmp_path / "x.json")
