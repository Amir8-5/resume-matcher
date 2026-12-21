from datetime import date

import pytest

from worker.resumes.level import estimate_level

TODAY = date(2026, 12, 21)


def estimate(education="", experience=""):
    blocks = [("education", education.splitlines()), ("experience", experience.splitlines())]
    return estimate_level(blocks, TODAY)


STUDENT = "University of Toronto Expected May 2028\nBachelor of Science in Computer Science"


def test_undergrad_is_an_intern_whatever_their_club_roles_add_up_to():
    result = estimate(
        STUDENT,
        "Formula Racing · Web Developer Sep 2022 – Present\n• Maintain the website\n"
        "Senior Project Lead 2021 - Present",
    )
    assert (result.level, result.note, result.degree) == (
        "intern",
        "graduating May 2028",
        "bachelor",
    )


@pytest.mark.parametrize(
    ("education", "level", "note"),
    [
        ("BSc Computer Science, Example University, 2028", "intern", "graduating 2028"),
        ("BSc, Sep 2023 – Present", "intern", "still studying"),
        ("BSc candidate, University of Waterloo", "intern", "still studying"),
        ("BSc Computer Science 09/2023 - 04/2028", "intern", "graduating Apr 2028"),
        # Close to graduating: applying for full-time jobs.
        ("BSc, Sep 2023 – April 2027", "new_grad", "graduating Apr 2027"),
        ("BSc, Expected 2026", "intern", "still studying"),
        ("BSc, May 2026", "new_grad", "graduated May 2026, less than a year of work experience"),
        # Neither the high school nor an award is a graduation.
        ("High School Diploma 2024\nBSc, May 2028\nDean's List 2025", "intern", None),
        ("BSc Computer Science", None, None),
        # Years since graduating and nothing dated since: don't guess.
        ("BSc, May 2015", None, None),
        ("", None, None),
    ],
)
def test_education_only(education, level, note):
    result = estimate(education)
    assert result.level == level
    if note:
        assert result.note == note


@pytest.mark.parametrize(
    ("experience", "level"),
    [
        ("Acme, Software Developer Jun 2025 – Present", "junior"),
        ("Acme, Software Developer Jan 2023 – Present", "mid"),
        ("Acme, Software Developer 2020 - 2023\nBeta, Senior Developer 2023 - Present", "senior"),
        # Overlapping roles count once.
        ("Acme, Developer Jan 2024 – Present\nBeta, Developer Jan 2024 – Present", "junior"),
        ("Acme, Staff Engineer Jan 2019 – Present", "staff_plus"),
        # Internships don't count, with the title on either side of the dates.
        ("Acme, Developer Intern Jan 2020 – Present", None),
        ("Acme Jan 2020 – Present\nSoftware Engineering Co-op\n• Built things", None),
        ("• Mentored students from 2019 to 2026", None),
    ],
)
def test_years_of_work(experience, level):
    assert estimate("", experience).level == level


def test_work_counts_from_the_first_degree():
    result = estimate("BSc, May 2025", "Cafe, Barista Jan 2018 – Dec 2025")
    assert result.level == "new_grad"
    career = estimate("MSc, May 2024\nBSc, May 2018", "Acme, Developer Jun 2018 – Present")
    assert (career.level, career.degree) == ("senior", "master")


def test_graduate_student_with_a_career_is_judged_by_the_work():
    result = estimate("MSc Computer Science, Expected May 2028", "Acme, Developer 2019 - 2025")
    assert result.level == "senior"
    assert result.note == "about 6 years of work experience, graduating May 2028"
    assert estimate("PhD, Expected May 2029", "Acme, Developer Jan 2025 – Jun 2025").level == (
        "intern"
    )
