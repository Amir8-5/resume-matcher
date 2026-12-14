import pytest

from core.resumes import Bullet, BulletEdit, EditError, Resume, apply_edits


def resume() -> Resume:
    return Resume(
        id="r",
        status="ready",
        file_hash="h",
        created_at="2026-12-14T00:00:00+00:00",
        bullets=[
            Bullet(1, "experience", "Built APIs", "Acme"),
            Bullet(2, "projects", "Wrote a CLI"),
            Bullet(3, "skills", "Languages: Go"),
        ],
    )


def same(r: Resume) -> list[BulletEdit]:
    return [BulletEdit(b.id, b.section, b.text, b.entry) for b in r.bullets]


def test_unchanged_list_changes_nothing():
    r = resume()
    assert apply_edits(r, same(r)) == []
    assert r.version == 0
    assert not any(b.edited for b in r.bullets)


def test_edit_add_delete_and_reorder():
    r = resume()
    stale = apply_edits(
        r,
        [
            BulletEdit(3, "skills", "Languages: Go, Rust"),
            BulletEdit(1, "experience", "Built APIs", "Acme"),
            BulletEdit(None, "projects", "  Wrote   a parser "),
        ],
    )

    assert stale == [3, 2]
    assert r.version == 1
    assert [(b.id, b.text, b.edited) for b in r.bullets] == [
        (3, "Languages: Go, Rust", True),
        (1, "Built APIs", False),
        (4, "Wrote a parser", True),
    ]


def test_moving_a_bullet_to_another_section_needs_a_new_vector():
    r = resume()
    edits = same(r)
    edits[0] = BulletEdit(1, "education", "Built APIs")
    assert apply_edits(r, edits) == [1]


@pytest.mark.parametrize(
    "edits",
    [
        [BulletEdit(9, "skills", "x y")],
        [BulletEdit(1, "skills", "a b"), BulletEdit(1, "skills", "c d")],
        [BulletEdit(None, "skills", "   ")],
        [BulletEdit(None, "skills", "x" * 501)],
        [BulletEdit(None, "skills", "x y")] * 81,
    ],
)
def test_invalid_edits(edits):
    r = resume()
    with pytest.raises(EditError):
        apply_edits(r, edits)
    assert r.version == 0
