"""FastAPI 앱 진입점: `uv run fastapi dev` (backend/pyproject.toml의 [tool.fastapi] 참고)"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI

from backend.routers import announcements, meta, runs, sources, stats
from backend.settings import BackendSettings
from scrap_core.db import init_db, make_engine, make_session_factory


def create_app(settings: BackendSettings | None = None) -> FastAPI:
    settings = settings or BackendSettings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = make_engine(settings.database_path)
        await init_db(engine)
        app.state.settings = settings
        app.state.engine = engine
        app.state.session_factory = make_session_factory(engine)
        yield
        await engine.dispose()

    app = FastAPI(
        title="지원사업 공고 대시보드 API",
        description="Playwright 비동기 크롤러가 수집한 공공기관 공고와 수집 현황을 제공합니다.",
        version="0.1.0",
        lifespan=lifespan,
    )

    api = APIRouter(prefix="/api")

    @api.get("/health", tags=["meta"])
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    for module in (stats, announcements, sources, runs, meta):
        api.include_router(module.router)
    app.include_router(api)

    if settings.frontend_dist.is_dir():
        app.frontend("/", directory=settings.frontend_dist)
    return app


app = create_app()
