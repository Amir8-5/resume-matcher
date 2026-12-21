import math

import numpy as np
import pytest

import core.coverage as coverage
from core.coverage import Requirement, ResumeProfile, score_job
from core.models import VECTOR_DIM
from core.resumes import Bullet


@pytest.fixture(autouse=True)
def no_centering(monkeypatch):
    """Zero means, so a test's angles are the similarities that get compared."""
    zero = np.zeros(VECTOR_DIM, dtype=np.float32)
    monkeypatch.setattr(coverage, "_means", lambda: (zero, zero))


def vec(similarity: float = 1.0) -> np.ndarray:
    """A unit vector with this cosine similarity to vec()."""
    out = np.zeros(VECTOR_DIM, dtype=np.float32)
    out[0], out[1] = similarity, math.sqrt(1 - similarity**2)
    return out


def must(text: str) -> Requirement:
    return Requirement(text, "must", 1.0)


def nice(text: str) -> Requirement:
    return Requirement(text, "nice", 0.5)


def run(bullets, requirements, similarities=None, vectors=None):
    if vectors is None:
        vectors = {b.id: vec() for b in bullets if b.is_embedded}
    profile = ResumeProfile(bullets, vectors)
    sims = similarities or [0.0] * len(requirements)
    return score_job(profile, requirements, profile.best_bullets(np.stack([vec(s) for s in sims])))


WORK = Bullet(1, "experience", "Built services in Python with Docker")
SKILLS = Bullet(2, "skills", "Python, SQL, Docker, Linux")


def test_named_skill_is_matched_and_a_missing_one_is_a_gap_however_similar():
    result = run([WORK], [must("Python experience"), must("Kubernetes or Terraform")], [0.0, 0.99])
    matched, gap = result.judgements
    assert (matched.outcome, matched.skills, matched.bullet) == ("matched", ("Python",), WORK)
    assert (gap.outcome, gap.skills, gap.bullet) == ("gap", ("Kubernetes", "Terraform"), None)
    assert result.tally("must") == coverage.Tally(1, 2)


def test_one_of_several_listed_skills_is_enough():
    (judgement,) = run([WORK], [must("Java, Go or Python")]).judgements
    assert (judgement.outcome, judgement.skills) == ("matched", ("Python",))


def test_evidence_prefers_work_over_a_skills_line_and_uses_other_sections_last():
    (both,) = run([SKILLS, WORK], [must("Python")]).judgements
    assert both.bullet == WORK
    (only_listed,) = run([SKILLS, WORK], [must("SQL")]).judgements
    assert only_listed.bullet == SKILLS
    course = Bullet(3, "education", "Coursework in Rust")
    (education,) = run([WORK, course], [must("Rust")]).judgements
    assert education.bullet == course


def test_entry_label_counts_as_evidence():
    project = Bullet(1, "projects", "Tracks workouts and goals", entry="FitLog | Kotlin, Firebase")
    (judgement,) = run([project], [must("Kotlin")]).judgements
    assert judgement.outcome == "matched"


def test_similarity_only_gives_possible_matches_and_never_gaps():
    reqs = [must("Works well with other teams"), must("Enjoys ambiguity")]
    result = run([WORK], reqs, [0.35, 0.05])
    assert [j.outcome for j in result.judgements] == ["possible", "unclear"]
    assert result.judgements[0].bullet == WORK
    assert result.tally("must") == coverage.Tally(0, 0)


def test_skills_lines_are_not_used_for_similarity():
    (judgement,) = run([SKILLS], [must("Works well with other teams")], [0.99]).judgements
    assert judgement.outcome == "unclear"


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("Bachelor's degree in Computer Science or equivalent", "degree"),
        ("BS or MS in economics", "degree"),
        ("5+ years of professional software development", "years"),
        ("3 - 5 yrs in a customer-facing role", "years"),
        ("Can travel up to 30% when needed", "travel"),
        ("Willingness to travel", "travel"),
    ],
)
def test_requirements_that_are_not_assessed(text, reason):
    result = run([WORK], [must(text)], [0.99])
    (judgement,) = result.judgements
    assert (judgement.outcome, judgement.reason) == ("not_assessed", reason)
    assert result.score is None
    assert result.tally("must") == coverage.Tally(0, 0)


def test_years_next_to_a_skill_are_flagged():
    (judgement,) = run([WORK], [must("5+ years of Python")]).judgements
    assert judgement.outcome == "matched"
    assert judgement.years_not_checked


def test_travel_industry_is_not_a_travel_requirement():
    (judgement,) = run([WORK], [must("Interest in the travel industry")]).judgements
    assert judgement.outcome == "unclear"


def test_score_weighs_musts_over_nices_and_named_skills_over_similarity():
    has_must = run([WORK], [must("Python"), nice("Kafka")]).score
    has_nice = run([WORK], [must("Kafka"), nice("Python")]).score
    only_similar = run([WORK], [must("Works well with other teams")], [0.99]).score
    assert has_must > has_nice
    assert has_must > only_similar


def test_more_evidence_beats_one_lucky_requirement():
    one_of_one = run([WORK], [must("Python")]).score
    eight_of_nine = run([WORK], [must("Python")] * 8 + [must("Kafka")]).score
    assert eight_of_nine > one_of_one


def test_resume_without_vectors_still_matches_named_skills():
    result = run([WORK], [must("Python"), must("Enjoys ambiguity")], vectors={})
    assert [j.outcome for j in result.judgements] == ["matched", "unclear"]


@pytest.mark.parametrize(
    "text",
    [
        "Passion for community, sustainability, and/or transportation",
        "Strong knowledge of CS fundamentals",
        "Available during Summer 2027 for the internship in Toronto",
        "Ability to thrive in a startup environment",
    ],
)
def test_vague_requirements_do_not_count_against_a_job(text):
    alone = run([WORK], [must("Python")]).score
    result = run([WORK], [must("Python"), must(text)])
    assert result.judgements[1].outcome == "unclear"
    assert result.score == alone
    # A posting with nothing but vague requirements still gets a (low) score.
    assert run([WORK], [must(text)]).score == pytest.approx(coverage.PRIOR_SCORE)


def test_other_unclear_requirements_still_lower_the_score():
    unrelated = "Close enterprise deals with finance teams, in an ambiguous environment"
    assert (
        run([WORK], [must("Python"), must(unrelated)]).score < run([WORK], [must("Python")]).score
    )


def test_a_high_degree_of_something_is_not_a_degree():
    (judgement,) = run([WORK], [must("A high degree of comfort designing systems")]).judgements
    assert judgement.outcome == "unclear"
