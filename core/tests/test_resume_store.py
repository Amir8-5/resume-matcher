import numpy as np

from core.resumes import Bullet, ResumeStore, upload_hash


def unit(*values: float) -> np.ndarray:
    v = np.array(values, dtype=np.float32)
    return v / np.linalg.norm(v)


def test_create_get_and_find_by_hash(redis_conn):
    store = ResumeStore(redis_conn)

    resume = store.create("abc123")

    assert len(resume.id) == 32
    assert store.get(resume.id) == resume
    assert store.find_by_hash("abc123").id == resume.id
    assert store.find_by_hash("other") is None
    assert 0 < store.expires_in(resume.id) <= 3600


def test_upload_hash_depends_on_the_visitor_and_the_file():
    mine = upload_hash("203.0.113.7", b"%PDF-")
    assert mine == upload_hash("203.0.113.7", b"%PDF-")
    assert mine != upload_hash("203.0.113.8", b"%PDF-")
    assert mine != upload_hash("203.0.113.7", b"%PDF-2")
    # The boundary between the two counts, not only the bytes in a row.
    assert upload_hash("203.0.113.7", b"8x") != upload_hash("203.0.113.78", b"x")


def test_failed_resume_is_not_reused_for_the_same_file(redis_conn):
    store = ResumeStore(redis_conn)
    resume = store.create("abc123")
    resume.status = "failed"
    store.save(resume)

    assert store.find_by_hash("abc123") is None


def test_vectors_round_trip_and_stale_ones_are_dropped(redis_conn):
    store = ResumeStore(redis_conn)
    resume = store.create("h")
    resume.bullets = [
        Bullet(1, "experience", "Built APIs"),
        Bullet(2, "skills", "Languages: Python"),
        Bullet(3, "education", "BSc Computer Science"),
    ]
    store.set_vectors(resume, {1: unit(1, 0), 2: unit(0, 1)}, unit(1, 1))

    resume.bullets = resume.bullets[1:]
    store.set_vectors(resume, {}, unit(0, 1))

    assert set(store.bullet_vectors(resume.id)) == {2}
    assert np.allclose(store.resume_vector(resume.id), unit(0, 1))
    assert store.get(resume.id).bullets[0].text == "Languages: Python"


def test_writes_to_an_expired_resume_do_nothing(redis_conn):
    store = ResumeStore(redis_conn)
    resume = store.create("h")
    redis_conn.delete(f"resume:{resume.id}")

    assert store.save(resume) == "gone"
    assert store.set_vectors(resume, {1: unit(1, 0)}, unit(1, 0)) == "gone"
    assert not redis_conn.exists(f"resume:{resume.id}")


def test_delete_removes_resume_and_its_hash_pointer(redis_conn):
    store = ResumeStore(redis_conn)
    resume = store.create("h")

    assert store.delete(resume.id) is True
    assert store.get(resume.id) is None
    assert store.find_by_hash("h") is None
    assert store.delete(resume.id) is False


def test_version_check_rejects_stale_writers(redis_conn):
    store = ResumeStore(redis_conn)
    resume = store.create("h")
    resume.version = 1
    assert store.save(resume, expected_version=0) == "ok"

    resume.status = "ready"
    assert store.save(resume, expected_version=0) == "conflict"
    assert store.set_vectors(resume, {}, None, expected_version=0) == "conflict"
    assert store.get(resume.id).status == "queued"
    assert store.save(resume, expected_version=1) == "ok"


def test_save_can_drop_vectors_atomically(redis_conn):
    store = ResumeStore(redis_conn)
    resume = store.create("h")
    resume.bullets = [Bullet(1, "experience", "Built APIs"), Bullet(2, "projects", "Wrote a CLI")]
    store.set_vectors(resume, {1: unit(1, 0), 2: unit(0, 1)}, unit(1, 1))

    resume.version = 1
    assert store.save(resume, expected_version=0, drop_vectors=[1]) == "ok"

    assert set(store.bullet_vectors(resume.id)) == {2}


def test_resume_vector_list_round_trips_without_numpy(redis_conn):
    store = ResumeStore(redis_conn)
    resume = store.create("h")
    assert store.resume_vector_list(resume.id) is None

    vec = unit(3, 4, 0)
    store.set_vectors(resume, {}, vec)

    loaded = store.resume_vector_list(resume.id)
    assert isinstance(loaded, list)
    assert all(isinstance(x, float) for x in loaded)
    assert np.allclose(loaded, vec)


def test_chosen_level_survives_a_job_that_writes_older_meta_back(redis_conn):
    store = ResumeStore(redis_conn)
    resume = store.create("h")
    resume.detected_level = "intern"
    resume.level_note = "graduating May 2028"
    store.save(resume)
    assert store.get(resume.id).level == "intern"

    in_flight = store.get(resume.id)
    assert store.choose_level(resume.id, "junior") == "ok"
    store.save(in_flight)
    after = store.get(resume.id)
    assert (after.level, after.detected_level) == ("junior", "intern")

    assert store.choose_level(resume.id, None) == "ok"
    assert store.get(resume.id).level == "intern"
    assert store.choose_level("0" * 32, "mid") == "gone"
    assert store.get("0" * 32) is None
