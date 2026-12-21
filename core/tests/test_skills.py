import pytest

from core.skills import find_skills, shows


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Experience with Python, Postgres and AWS", {"Python", "PostgreSQL", "AWS"}),
        ("Containers (Docker, K8s)", {"Docker", "Kubernetes"}),
        ("Working knowledge of CI/CD and Node.js.", {"CI/CD", "Node.js"}),
        ("C#, C++ and .NET Core", {"C#", "C++", ".NET"}),
        # The longest name wins.
        ("Built apps in React Native", {"React Native"}),
        ("Java, not JavaScript", {"Java", "JavaScript"}),
        ("Terraform or CloudFormation", {"Terraform", "Infrastructure as code"}),
        ("Nothing technical here", set()),
        ("", set()),
    ],
)
def test_finds_named_skills(text, expected):
    assert find_skills(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Languages: Python, Go, C", {"Python", "Go", "C"}),
        ("Strong Go skills", {"Go"}),
        ("particularly Go and/or Rust", {"Go", "Rust"}),
        ("Python or R.", {"Python", "R"}),
        ("C/C++", {"C", "C++"}),
        ("Go-to-Market (GTM) strategy", set()),
        ("our go to market plan", set()),
        ("Go above and beyond", set()),
        ("R&D budgets", set()),
        ("C-suite presence", set()),
        ("Series A, B, C funding", set()),
        ("Excel at communication", set()),
        ("Proficiency in Excel", {"Excel"}),
        ("a swift reply and the rest of the team", set()),
        ("Spring 2027 internship", set()),
        ("Java/Spring", {"Java", "Spring"}),
    ],
)
def test_everyday_words_need_the_right_context(text, expected):
    assert find_skills(text) == expected


def test_shows_adds_implied_skills():
    assert shows(frozenset({"FastAPI"})) == {"FastAPI", "Python", "REST APIs"}
    # It doesn't work backwards: Docker isn't evidence of Kubernetes.
    assert "Kubernetes" not in shows(find_skills("Docker and Python"))
