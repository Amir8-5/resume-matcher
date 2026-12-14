"""Splitter tests on HTML shaped like the stored Greenhouse postings."""

import pytest

from worker.requirements.split import (
    MAX_CHUNKS,
    Requirement,
    classify_heading,
    clean_item,
    extract_requirements,
)


def texts(reqs: list[Requirement]) -> list[tuple[str, str]]:
    return [(r.kind, r.text) for r in reqs]


@pytest.mark.parametrize(
    ("heading", "section"),
    [
        ("Requirements", "must"),
        ("Minimum Qualifications:", "must"),
        ("What you’ll bring", "must"),
        ("What we look for:", "must"),
        ("The secret ingredients we're looking for", "must"),
        ("*Required:", "must"),
        ("Preferred Qualifications", "nice"),
        ("Bonus points", "nice"),
        ("Desired:", "nice"),
        ("What you'll do", "other"),
        ("Responsibilities:", "other"),
        ("Benefits", "boilerplate"),
        ("About Stripe", "boilerplate"),
        ("Why Mozilla?", "boilerplate"),
        ("Compensation & Benefits", "boilerplate"),
        ("The Okta Experience", "other"),
        ("#LI-Remote", "boilerplate"),
    ],
)
def test_classify_heading(heading, section):
    assert classify_heading(heading) == section


def test_clean_item_strips_bullets_and_whitespace():
    assert clean_item("  •  Five years of   Python ") == "Five years of Python"
    assert len(clean_item("word " * 200)) <= 500


def test_bold_paragraph_headings_split_must_and_nice():
    html = """
    <p><strong>About us</strong></p><p>We build payments.</p>
    <p><strong>What you'll do</strong></p>
    <ul><li>Design and ship backend services</li></ul>
    <p><strong>Requirements</strong></p>
    <ul>
      <li>3+ years of experience with Python</li>
      <li>Experience with Kubernetes is a plus</li>
    </ul>
    <h3>Nice to have</h3>
    <ul><li>Familiarity with Rust or Go</li></ul>
    <p><strong>Benefits</strong></p>
    <ul><li>Health coverage for your whole family</li></ul>
    """
    reqs = extract_requirements(html)

    assert texts(reqs) == [
        ("must", "3+ years of experience with Python"),
        ("nice", "Experience with Kubernetes is a plus"),
        ("nice", "Familiarity with Rust or Go"),
    ]
    assert [r.weight for r in reqs] == [1.0, 0.5, 0.5]


def test_bare_strong_heading_inside_a_div():
    html = """<div>
    <strong>What you'll do:</strong>
    <ul><li>Operate production systems at scale</li></ul>
    <strong>What you'll bring:</strong>
    <ul><li>Strong programming skills in Python</li></ul>
    <strong>What you'll get:</strong>
    <ul><li>Generous parental leave for everyone</li></ul>
    </div>"""

    assert texts(extract_requirements(html)) == [("must", "Strong programming skills in Python")]


def test_requirement_paragraphs_when_the_section_has_no_list():
    html = """
    <p><strong>Required Knowledge and Skills</strong></p>
    <p>5+ years of Java experience. Deep expertise in distributed systems.</p>
    <p><strong>The Okta Experience</strong></p>
    <ul><li>Amazing benefits for the whole team</li></ul>
    """

    assert texts(extract_requirements(html)) == [
        ("must", "5+ years of Java experience."),
        ("must", "Deep expertise in distributed systems."),
    ]


def test_fallback_uses_list_items_outside_boilerplate():
    html = """
    <p><strong>The role</strong></p>
    <ul><li>Build data pipelines in Spark</li><li>Ok</li></ul>
    <p><strong>Benefits:</strong></p>
    <ul><li>Unlimited paid time off policy</li></ul>
    """

    assert texts(extract_requirements(html)) == [("must", "Build data pipelines in Spark")]


def test_fallback_to_sentences_skips_boilerplate_paragraphs():
    html = """
    <p>You will build APIs used by millions. We are an equal opportunity employer.</p>
    <p><strong>Benefits designed for you</strong><br>Our benefits include stipends.</p>
    <ul><li>Health coverage at no cost to you</li></ul>
    """

    assert texts(extract_requirements(html)) == [("must", "You will build APIs used by millions.")]


def test_plain_text_without_tags():
    assert texts(extract_requirements("Experience with SQL databases. Good communication.")) == [
        ("must", "Experience with SQL databases.")
    ]


def test_duplicates_and_short_items_are_dropped():
    html = """<h2>Requirements</h2>
    <ul><li>Experience with Python 3</li><li>experience with python 3</li><li>SQL</li></ul>"""

    assert texts(extract_requirements(html)) == [("must", "Experience with Python 3")]


def test_cap_drops_nice_items_before_musts():
    musts = "".join(f"<li>Must have skill number {i}</li>" for i in range(MAX_CHUNKS - 2))
    nices = "".join(f"<li>Nice extra skill number {i}</li>" for i in range(5))
    html = f"<h2>Requirements</h2><ul>{musts}</ul><h2>Bonus</h2><ul>{nices}</ul>"

    reqs = extract_requirements(html)

    assert len(reqs) == MAX_CHUNKS
    assert sum(r.kind == "must" for r in reqs) == MAX_CHUNKS - 2
    assert [r.text for r in reqs if r.kind == "nice"] == [
        "Nice extra skill number 0",
        "Nice extra skill number 1",
    ]


def test_empty_content():
    assert extract_requirements("") == []
