"""Mean vectors that core.coverage subtracts before comparing (build step 5a).

Rebuild with `worker build-centering` after changing the embedding model, and check
POSSIBLE_CUTOFF again: it is only valid for the means it was chosen with.
"""

import json
from pathlib import Path

import numpy as np
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import distinct_on

from core.embedding import MODEL_NAME, Embedder
from core.models import JobChunk

DEFAULT_PATH = Path("core/src/core/data/centering.json")

# Made-up resume bullets from many fields, so the mean bullet isn't tied to one of them.
BACKGROUND_BULLETS = (
    "Managed a retail store and its weekly staff schedule",
    "Prepared meals in a busy hotel kitchen",
    "Taught high school mathematics to classes of 30 students",
    "Led marketing campaigns on social media",
    "Wrote firmware in C for an embedded sensor",
    "Trained a neural network for image classification",
    "Closed enterprise sales deals and grew existing accounts",
    "Recruited engineers for a growing startup",
    "Audited financial statements for public companies",
    "Designed posters and brand assets for local events",
    "Ran container clusters and automated their provisioning",
    "Built a mobile app that tracks workouts",
    "Analyzed survey data and presented the results to management",
    "Handled customer support tickets over email and phone",
    "Coordinated 40 volunteers for a charity event",
    "Built data pipelines that load events into a warehouse",
    "Drafted contracts and reviewed vendor agreements",
    "Researched protein folding in a university lab",
    "Built a web page with a searchable product list",
    "Wrote weekly reports on spending for the finance team",
    "Tutored first-year students in introductory programming",
    "Reduced page load time by caching repeated queries",
    "Wrote automated tests and fixed bugs before each release",
    "Mentored two interns and reviewed their code",
    "Organized a hackathon with 200 participants",
    "Planned the product roadmap with design and engineering",
    "Interviewed users and turned findings into wireframes",
    "Maintained internal tools used by the operations team",
    "Investigated production incidents and wrote postmortems",
    "Translated documents between French and English",
    "Operated a forklift and tracked warehouse inventory",
    "Built a chess engine as a personal project",
)


def build_centering(session, embedder: Embedder, path: Path) -> int:
    """Write the mean requirement and bullet vectors; returns the requirement count."""
    # Distinct texts, so postings repeated across cities don't pull the mean.
    rows = session.execute(
        select(JobChunk.text, JobChunk.embedding)
        .ext(distinct_on(JobChunk.text))
        .order_by(JobChunk.text)
    ).all()
    if not rows:
        raise ValueError("no embedded requirements; run `worker embed-jobs` first")
    passages = np.asarray([np.asarray(r.embedding, dtype=np.float32) for r in rows])
    queries = embedder.embed_queries(list(BACKGROUND_BULLETS))
    data = {
        "model": MODEL_NAME,
        "requirements": len(rows),
        "passage_mean": [round(float(x), 6) for x in passages.mean(axis=0)],
        "query_mean": [round(float(x), 6) for x in queries.mean(axis=0)],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data) + "\n", encoding="utf-8", newline="\n")
    return len(rows)
