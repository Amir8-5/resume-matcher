import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from sqlalchemy import Engine, inspect
from sqlalchemy.engine import URL
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from core.migrate import alembic_config
from core.models import Base, Company, Job


def test_migrations_match_models(db_engine: Engine) -> None:
    with db_engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    assert diff == [], f"models and migrations differ; run `uv run migrate revision`: {diff}"


def test_jobs_hnsw_index_exists(db_engine: Engine) -> None:
    indexes = {idx["name"]: idx for idx in inspect(db_engine).get_indexes("jobs")}
    assert "ix_jobs_job_vector_hnsw" in indexes
    hnsw = indexes["ix_jobs_job_vector_hnsw"]
    assert hnsw["dialect_options"]["postgresql_using"] == "hnsw"


def test_downgrade_to_base_and_back(db_engine: Engine, db_url: URL) -> None:
    cfg = alembic_config(db_url.render_as_string(hide_password=False))
    command.downgrade(cfg, "base")
    assert set(inspect(db_engine).get_table_names()) == {"alembic_version"}
    command.upgrade(cfg, "head")
    assert {"companies", "jobs", "raw_postings"} <= set(inspect(db_engine).get_table_names())


def _company(session: Session) -> Company:
    company = Company(name="Faire", source="greenhouse", board_token="faire")
    session.add(company)
    session.flush()
    return company


def _job(company: Company, external_id: str = "123", **overrides: object) -> Job:
    fields = {
        "company": company,
        "source": "greenhouse",
        "external_id": external_id,
        "title": "Software Engineer",
        "url": "https://job-boards.greenhouse.io/faire/jobs/123",
        "content_hash": "abc",
    }
    fields.update(overrides)
    return Job(**fields)


def test_job_defaults(db_session: Session) -> None:
    job = _job(_company(db_session))
    db_session.add(job)
    db_session.flush()
    db_session.refresh(job)
    assert job.status == "open"
    assert job.is_canada is False
    assert job.first_seen_at is not None
    assert job.company.board_token == "faire"


def test_job_unique_per_source_and_external_id(db_session: Session) -> None:
    company = _company(db_session)
    db_session.add(_job(company))
    db_session.flush()
    db_session.add(_job(company))
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_job_status_is_checked(db_session: Session) -> None:
    db_session.add(_job(_company(db_session), status="archived"))
    with pytest.raises(IntegrityError):
        db_session.flush()


def test_job_level_is_checked(db_session: Session) -> None:
    company = _company(db_session)
    db_session.add(_job(company, "1", level="intern"))
    db_session.add(_job(company, "2"))
    db_session.flush()
    db_session.add(_job(company, "3", level="wizard"))
    with pytest.raises(IntegrityError):
        db_session.flush()
