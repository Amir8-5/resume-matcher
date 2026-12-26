from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime config shared by the api and worker, read from environment variables."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Plain postgresql:// URL (what Compose and hosting providers hand out);
    # core.db switches it to the psycopg 3 driver for SQLAlchemy.
    # Default targets the Compose Postgres from the host (published on 5433). 127.0.0.1, not
    # localhost: Windows tries IPv6 first, where nothing listens, and loses 2 s per connection.
    database_url: str = "postgresql://resume_matcher:resume_matcher@127.0.0.1:5433/resume_matcher"
    redis_url: str = "redis://127.0.0.1:6379/0"

    # Rate limits, per visitor (IP address) unless noted. See api.limits.
    rate_upload_attempts_per_hour: int = 30
    rate_resumes_per_hour: int = 5
    rate_resumes_per_day: int = 20
    rate_resumes_site_per_hour: int = 200  # all visitors together
    rate_bullet_saves_per_hour: int = 60
    rate_match_searches_per_minute: int = 30
    rate_match_details_per_minute: int = 60


@lru_cache
def get_settings() -> Settings:
    return Settings()
