from datetime import UTC, date, datetime

import pytest
from sqlalchemy import text
from sqlmodel import select

from scrap_core.db import init_db, make_engine, make_session_factory
from scrap_core.models import Announcement, CrawlRun, Source


@pytest.fixture
async def session(tmp_path):
    engine = make_engine(tmp_path / "t.db")
    await init_db(engine)
    await init_db(engine)  # 멱등성
    factory = make_session_factory(engine)
    async with factory() as s:
        yield s
    await engine.dispose()


def _source(**kw) -> Source:
    base = dict(
        id=246,
        org_code="bizInfo",
        org_name="기업마당",
        category="통합포털",
        region="전국",
        list_url="https://example.com/list?page={no}",
        list_selector="css=table > tbody > tr",
    )
    return Source(**(base | kw))


async def test_wal_and_foreign_keys_enabled(session):
    mode = (await session.exec(text("PRAGMA journal_mode"))).scalar_one()
    fk = (await session.exec(text("PRAGMA foreign_keys"))).scalar_one()
    assert mode == "wal"
    assert fk == 1


async def test_datetimes_roundtrip_as_utc_aware(session):
    session.add(_source())
    run = CrawlRun(params={"max_pages": 2})
    session.add(run)
    await session.commit()
    loaded = (await session.exec(select(CrawlRun))).one()
    assert loaded.queued_at.tzinfo is UTC
    assert loaded.params == {"max_pages": 2}


async def test_fts_trigram_search_tracks_insert_update_delete(session):
    session.add(_source())
    await session.commit()  # 관계(relationship)를 두지 않으므로 부모 행을 먼저 커밋한다
    now = datetime.now(UTC)
    a = Announcement(
        source_id=246,
        external_id="1",
        title="2026년 중소기업 수출바우처 참여기업 모집 공고",
        url="https://example.com/1",
        posted_on=date(2026, 11, 1),
        first_seen_at=now,
        last_seen_at=now,
    )
    session.add(a)
    await session.commit()

    async def search(q: str) -> list[int]:
        rows = await session.exec(
            text("SELECT rowid FROM announcement_fts WHERE announcement_fts MATCH :q"),
            params={"q": q},
        )
        return [r[0] for r in rows]

    assert await search('"수출바우처"') == [a.id]
    assert await search('"바우처"') == [a.id]

    a.title = "창업 도약패키지 모집"
    session.add(a)
    await session.commit()
    assert await search('"바우처"') == []
    assert await search('"도약패키지"') == [a.id]

    await session.delete(a)
    await session.commit()
    assert await search('"도약패키지"') == []


async def test_init_db_adds_new_nullable_columns_to_existing_db(tmp_path):
    engine = make_engine(tmp_path / "old.db")
    await init_db(engine)
    async with engine.begin() as conn:
        await conn.execute(text("ALTER TABLE announcement DROP COLUMN discovered_on"))
    await init_db(engine)  # 예전 스키마 DB에 컬럼이 다시 추가돼야 한다
    async with engine.connect() as conn:
        cols = {r[1] for r in await conn.execute(text("PRAGMA table_info(announcement)"))}
    assert "discovered_on" in cols
    await engine.dispose()
