from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from backend.deps import get_today
from backend.main import create_app
from backend.settings import BackendSettings
from scrap_core.db import init_db, make_engine, make_session_factory
from scrap_core.models import Announcement, CrawlResult, CrawlRun, Source

TODAY = date(2026, 11, 25)
NOW = datetime(2026, 11, 25, 3, 0, tzinfo=UTC)


def _source(id_: int, **kw) -> Source:
    base = dict(
        id=id_, org_code=f"s{id_}", org_name=f"기관{id_}", category="유관기관", region="경기",
        list_url=f"https://s{id_}.kr/l?p={{no}}", list_selector="css=tr",
    )  # fmt: skip
    return Source(**(base | kw))


def _ann(id_: int, source_id: int, title: str, **kw) -> Announcement:
    base = dict(
        id=id_, source_id=source_id, external_id=str(id_), title=title, url=f"https://x.kr/{id_}",
        kind="support", first_seen_at=NOW, last_seen_at=NOW,
    )  # fmt: skip
    return Announcement(**(base | kw))


@pytest.fixture
async def db_path(tmp_path):
    path = tmp_path / "api.db"
    engine = make_engine(path)
    await init_db(engine)
    factory = make_session_factory(engine)
    async with factory() as s:
        s.add_all([
            _source(1, org_name="경기테크노파크"),
            _source(2, org_name="서울구청", category="지자체", region="서울", is_notice_board=True),
            _source(3, org_name="꺼진기관", enabled=False),
        ])  # fmt: skip
        s.add(CrawlRun(id=1, status="completed", trigger="cli", started_at=NOW - timedelta(minutes=5),
                       finished_at=NOW, total_sources=2, done_sources=2, ok_count=1, error_count=1,
                       new_items=4))  # fmt: skip
        await s.commit()
        s.add_all([
            CrawlResult(run_id=1, source_id=1, status="ok", items_found=3, items_new=3,
                        started_at=NOW, finished_at=NOW),
            CrawlResult(run_id=1, source_id=2, status="error", error_type="timeout",
                        error_message="시간 초과", started_at=NOW, finished_at=NOW),
            _ann(1, 1, "2026년 수출바우처 참여기업 모집", posted_on=TODAY,
                 apply_start=TODAY - timedelta(days=3), apply_end=TODAY + timedelta(days=3)),
            _ann(2, 1, "스마트공장 구축 지원사업 공고", posted_on=TODAY - timedelta(days=3),
                 apply_end=TODAY - timedelta(days=1)),
            _ann(3, 1, "R&D 과제 공고", posted_on=None, discovered_on=None),
            _ann(4, 2, "공시송달 공고", kind="general", kind_reason="공시송달",
                 posted_on=TODAY - timedelta(days=10)),
        ])  # fmt: skip
        await s.commit()
    await engine.dispose()
    return path


@pytest.fixture
def client(db_path, tmp_path):
    app = create_app(
        BackendSettings(database_path=db_path, frontend_dist=tmp_path / "none", sse_poll_sec=0.05)
    )
    app.dependency_overrides[get_today] = lambda: TODAY
    with TestClient(app) as c:
        yield c
