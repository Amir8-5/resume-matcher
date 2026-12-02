from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime config shared by the api and worker, read from environment variables."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Plain postgresql:// URL (what Compose and hosting providers hand out);
    # core.db switches it to the psycopg 3 driver for SQLAlchemy.
    # Default targets the Compose Postgres from the host (published on 5433).
    database_url: str = "postgresql://resume_matcher:resume_matcher@localhost:5433/resume_matcher"
    redis_url: str = "redis://localhost:6379/0"


@lru_cache
def get_settings() -> Settings:
    return Settings()
