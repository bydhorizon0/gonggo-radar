from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from scrap_core.db import default_db_path

DEFAULT_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36"
)


class CrawlerSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_path: Path = Field(default_factory=default_db_path)
    crawl_concurrency: int = Field(default=8, ge=1, le=64)
    crawl_per_host: int = Field(default=2, ge=1)
    crawl_max_pages: int = Field(default=2, ge=1, le=10)
    crawl_nav_timeout_sec: float = 20
    crawl_list_wait_sec: float = 8
    crawl_source_timeout_sec: float = 90
    crawl_retries: int = Field(default=2, ge=0)
    crawl_headless: bool = True
    crawl_schedule_minutes: int = Field(default=0, ge=0)
    worker_poll_sec: float = 2
    user_agent: str = DEFAULT_UA
