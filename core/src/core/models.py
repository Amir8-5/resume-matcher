"""ORM models. Postgres is the source of truth; columns for later build steps
(track, parsed locations) arrive in their own migrations."""

from datetime import datetime
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    Text,
    UniqueConstraint,
    false,
    func,
    text,
    true,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from core.levels import LEVELS

# Stable constraint names so Alembic autogenerate produces predictable migrations.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

JOB_STATUSES = ("open", "closed")
CHUNK_KINDS = ("must", "nice")
# e5-small-v2 output size; vectors are stored unit-length.
VECTOR_DIM = 384


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class Company(Base):
    """A job source we pull from, e.g. one Greenhouse board (hand-seeded)."""

    __tablename__ = "companies"
    __table_args__ = (UniqueConstraint("source", "board_token"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(Text)
    board_token: Mapped[str] = mapped_column(Text)
    active: Mapped[bool] = mapped_column(server_default=true())
    # ETag of the last board response, for conditional GETs (304 = unchanged).
    etag: Mapped[str | None] = mapped_column(Text)
    last_fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    jobs: Mapped[list["Job"]] = relationship(back_populates="company")


class RawPosting(Base):
    """Latest raw API payload per posting, so parsing can be redone without refetching."""

    __tablename__ = "raw_postings"
    __table_args__ = (UniqueConstraint("source", "external_id"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), index=True
    )
    source: Mapped[str] = mapped_column(Text)
    external_id: Mapped[str] = mapped_column(Text)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (
        UniqueConstraint("source", "external_id"),
        CheckConstraint(
            "status IN (" + ", ".join(f"'{s}'" for s in JOB_STATUSES) + ")", name="status"
        ),
        CheckConstraint("level IN (" + ", ".join(f"'{v}'" for v in LEVELS) + ")", name="level"),
        # Listing query: open (Canadian) jobs, newest posted first, keyset-paginated.
        Index(
            "ix_jobs_listing",
            "status",
            "is_canada",
            text("posted_at DESC NULLS LAST"),
            text("id DESC"),
        ),
        # Stage 1 ANN search over embedded jobs (pgvector 0.8.x iterative scan).
        Index(
            "ix_jobs_job_vector_hnsw",
            "job_vector",
            postgresql_using="hnsw",
            postgresql_with={"m": 16, "ef_construction": 64},
            postgresql_ops={"job_vector": "vector_cosine_ops"},
            postgresql_where=text("job_vector IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), index=True
    )
    source: Mapped[str] = mapped_column(Text)
    external_id: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text)
    url: Mapped[str] = mapped_column(Text)
    # Free-text location as the source gives it; parsed city/province/country come in step 7.
    location_raw: Mapped[str | None] = mapped_column(Text)
    is_canada: Mapped[bool] = mapped_column(server_default=false())
    language: Mapped[str | None] = mapped_column(Text)
    description_text: Mapped[str | None] = mapped_column(Text)
    # When the company first published it (Greenhouse first_published), if known.
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # The source's own last-modified time (Greenhouse updated_at).
    source_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    status: Mapped[str] = mapped_column(Text, server_default="open")
    content_hash: Mapped[str] = mapped_column(Text)
    # Normalized mean of the job's requirement vectors (stage 1 search unit).
    job_vector: Mapped[list[float] | None] = mapped_column(Vector(VECTOR_DIM))
    # content_hash the chunks and job_vector were built from; NULL = never embedded.
    embedded_hash: Mapped[str | None] = mapped_column(Text)
    # From the title and must-have requirements (core.levels); NULL = the posting doesn't say.
    level: Mapped[str | None] = mapped_column(Text)
    # Years of experience the must-have requirements ask for.
    min_years: Mapped[float | None] = mapped_column(Float)

    company: Mapped[Company] = relationship(back_populates="jobs")
    chunks: Mapped[list["JobChunk"]] = relationship(
        back_populates="job", cascade="all, delete-orphan", passive_deletes=True
    )


class JobChunk(Base):
    """One requirement bullet of a job, with its embedding (used by stage 2)."""

    __tablename__ = "job_chunks"
    __table_args__ = (
        UniqueConstraint("job_id", "position"),
        CheckConstraint("kind IN (" + ", ".join(f"'{k}'" for k in CHUNK_KINDS) + ")", name="kind"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"))
    # Order within the posting, from 0.
    position: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(Text)
    weight: Mapped[float] = mapped_column(Float)
    embedding: Mapped[list[float]] = mapped_column(Vector(VECTOR_DIM))

    job: Mapped[Job] = relationship(back_populates="chunks")
