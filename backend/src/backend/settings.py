from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from scrap_core.db import default_db_path

REPO_ROOT = Path(__file__).resolve().parents[3]


class BackendSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_path: Path = Field(default_factory=default_db_path)
    # 빌드된 React 앱 위치. 있으면 FastAPI가 함께 서빙한다.
    frontend_dist: Path = REPO_ROOT / "frontend" / "dist"
    sse_poll_sec: float = 1.0
