import pytest

from core.levels import (
    LEVELS,
    job_level,
    level_fit,
    level_gap,
    missing_degree,
    near_levels,
    required_degree,
    required_years,
)


@pytest.mark.parametrize(
    ("texts", "years"),
    [
        (["5+ years of professional software development"], 5),
        (["2–12+ years of industry software engineering experience"], 2),
        (["2 to 3 years of experience in credit risk"], 2),
        (["You have a total of 1.5+ years of experience as a software engineer."], 1.5),
        (["Minimum of five years of hands-on experience"], 5),
        (["4 + years of B2B SaaS sales experience"], 4),
        # The strictest requirement decides, within one text and across them.
        (["4+ years of closing experience and 1+ year of SDR experience"], 4),
        (["1–2 years building AI agents", "6–8 years of integration experience"], 6),
        (["Bachelor's degree from a 4-year institution"], None),
        (["Master's students should have less than 2 years of full-time experience"], None),
        (["At least 1 year of university education"], None),
        (["Our company has 25 years of experience in retail"], None),
        (["Strong knowledge of CS fundamentals"], None),
        ([], None),
    ],
)
def test_required_years(texts, years):
    assert required_years(texts) == years


# Titles from the ingested boards.
@pytest.mark.parametrize(
    ("title", "years", "level"),
    [
        ("Software Engineer Intern, Backend (Summer 2027 - Toronto)", None, "intern"),
        ("PhD Data Scientist, Intern", 3, "intern"),
        ("Software Engineer, New Grad", None, "new_grad"),
        ("Software Engineer, Early Career — Immediate Start", None, "new_grad"),
        ("Brex Rotational Program", None, "new_grad"),
        ("Staff Software Engineer - Privileged Access Management (PAM)", 5, "staff_plus"),
        ("Director, Analytics Engineering", None, "staff_plus"),
        ("Head of KYC", None, "staff_plus"),
        ("Engineering Manager II, Performance Ad Formats", None, "staff_plus"),
        ("Manager, Software Engineering (Code Standards)", None, "staff_plus"),
        ("Senior Manager, Fraud Operations", None, "staff_plus"),
        ("Sr. Software Engineer - Full Stack", 3, "senior"),
        ("Senior Product Manager", None, "senior"),
        ("Solutions Architect - FSI", None, "senior"),
        ("Lead Software Developer", None, "senior"),
        ("Product Manager, Ad Formats", None, "mid"),
        ("Product Manager, Ad Formats", 7, "senior"),
        ("Intermediate Backend Engineer", 2, "mid"),
        ("Software Engineer 3, Agentic Integrations", None, "mid"),
        ("Software Engineer II, Backend", 1.5, "junior"),
        ("Software Engineer II", 3, "mid"),
        ("Software Engineer II", None, "mid"),
        ("Software Engineer I, Backend", None, "junior"),
        ("Finance Associate", None, "junior"),
        ("Finance Associate", 4, "mid"),
        ("Software Engineer, Crypto Expansion", 2, "junior"),
        ("Security Engineer, IAM", 5, "senior"),
        ("Backend / API Engineer, Radar", None, None),
        ("Web Engineer, International", None, None),
        ("Executive Assistant, Office of the CTO", None, None),
        ("Chief of Staff", 6, "senior"),
    ],
)
def test_job_level_on_real_titles(title, years, level):
    requirements = [f"{years}+ years of experience"] if years else ["Python"]
    assert job_level(title, requirements)[0] == level


def test_job_level_returns_the_years_except_for_internships():
    assert job_level("Data Engineer", ["2+ years of experience"]) == ("junior", 2)
    assert job_level("Data Engineer Intern", ["2+ years of experience"]) == ("intern", None)


def test_fit_is_best_at_the_same_level_and_falls_with_distance():
    for i, resume in enumerate(LEVELS):
        row = [level_fit(resume, job) for job in LEVELS]
        assert row[i] == max(row) == 1.0
        assert row[: i + 1] == sorted(row[: i + 1])
        assert row[i:] == sorted(row[i:], reverse=True)
        assert min(row) > 0  # never hidden


def test_unknown_levels():
    assert level_fit(None, "staff_plus") == 1.0
    assert level_fit("intern", "mid") < level_fit("intern", None) < level_fit("intern", "junior")
    assert level_gap(None, "senior") is None
    assert level_gap("intern", None) is None


def test_near_levels_and_gap():
    assert near_levels("intern") == ("intern", "new_grad", "junior")
    assert near_levels("senior") == ("mid", "senior", "staff_plus")
    assert level_gap("intern", "senior") == "above"
    assert level_gap("intern", "junior") == "above"
    assert level_gap("intern", "new_grad") is None
    assert level_gap("senior", "intern") == "below"


@pytest.mark.parametrize(
    ("title", "requirement", "degree"),
    [
        ("PhD Machine Learning Engineer, Intern", "Pursuit of a PhD or Master's degree", "phd"),
        ("Master's Machine Learning Engineer, Intern", "Python", "master"),
        ("Data Science Intern", "Currently pursuing a Masters or PhD degree", "master"),
        ("Software Engineer Intern", "Pursuing a Bachelor's or Master's degree", "bachelor"),
        ("Software Engineer Intern", "Familiar with MS Office and Scrum Master duties", None),
        ("Software Engineer Intern", "Comfort with a high degree of ambiguity", None),
    ],
)
def test_required_degree(title, requirement, degree):
    assert required_degree(title, [requirement]) == degree


def test_missing_degree_only_applies_to_student_roles():
    needs_phd = ("PhD Data Scientist, Intern", ["Enrolled in a PhD program"])
    assert missing_degree("bachelor", "intern", *needs_phd) == "phd"
    assert missing_degree("phd", "intern", *needs_phd) is None
    assert missing_degree(None, "intern", *needs_phd) is None
    assert missing_degree("bachelor", "mid", "Data Scientist", ["PhD preferred"]) is None
