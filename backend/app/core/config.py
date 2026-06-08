"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def _find_env_file() -> tuple[str, ...]:
    """Look for .env in cwd, backend/ parent and project root."""

    candidates: list[Path] = []
    here = Path(__file__).resolve()
    for parent in [Path.cwd(), here.parent, here.parent.parent, here.parent.parent.parent, here.parent.parent.parent.parent]:
        env_path = parent / ".env"
        if env_path.exists() and env_path not in candidates:
            candidates.append(env_path)
    return tuple(str(p) for p in candidates) or (".env",)


class Settings(BaseSettings):
    """Strongly-typed settings populated from .env / environment."""

    model_config = SettingsConfigDict(
        env_file=_find_env_file(),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "CanadianTireScraper"
    app_env: Literal["development", "staging", "production"] = "development"
    app_debug: bool = True
    app_secret_key: str = "change-me"
    api_key: str = Field(default="dev-api-key", description="Static API key for internal use")

    # Database
    database_url: str = "postgresql+asyncpg://ctscraper:ctscraper_dev_password@db:5432/ctscraper"
    sync_database_url: str = "postgresql+psycopg2://ctscraper:ctscraper_dev_password@db:5432/ctscraper"

    # Redis / Celery
    redis_url: str = "redis://redis:6379/0"
    celery_broker_url: str = "redis://redis:6379/0"
    celery_result_backend: str = "redis://redis:6379/1"

    # Scraper
    scraper_base_url: str = "https://www.canadiantire.ca"
    # Cap the number of stores walked per run. ``None`` = the full national
    # network (~780 stores from the store sitemap). Set a small int to scope
    # a run (e.g. major stores only) without touching code.
    scraper_max_stores: int | None = None
    scraper_request_delay: float = 2.0
    scraper_max_retries: int = 3
    scraper_user_agent: str = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
    )
    scraper_proxy_url: str | None = None

    # Email
    email_provider: Literal["smtp", "sendgrid", "console"] = "console"
    smtp_host: str = "localhost"
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = None
    email_from: str = "alerts@example.com"
    email_from_name: str = "Canadian Tire Price Alerts"

    # Alert cooldown
    alert_cooldown_hours: int = 24

    # Rate limiting (applied to /api/scraper/run per spec §5.2)
    scrape_trigger_min_interval_seconds: int = 30
    scrape_trigger_max_per_hour: int = 20

    # robots.txt politeness
    scraper_respect_robots: bool = True
    scraper_robots_url: str = "https://www.canadiantire.ca/robots.txt"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
