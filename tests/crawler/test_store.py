from datetime import date

from sqlalchemy import text

from crawler.engine.extract import ParsedItem
from crawler.sites.models import SiteConfig
from crawler.store import SourceOutcome
from scrap_core.enums import AnnouncementKind, ErrorType, ResultStatus, RunStatus, RunTrigger
from scrap_core.models import utcnow
from scrap_core.run_params import RunParams


def site(id_: int = 1, **kw) -> SiteConfig:
    base = dict(
        id=id_, org_code=f"s{id_}", org_name=f"기관{id_}", category="유관기관", region="경기",
        list_url="https://ex.kr/l?p={no}", list_selector="css=tr",
    )  # fmt: skip
    return SiteConfig(**(base | kw))


def item(ext: str, title: str = "창업 지원사업 모집", **kw) -> ParsedItem:
    base = dict(
        external_id=ext, title=title, url=f"https://ex.kr/v/{ext}", kind=AnnouncementKind.SUPPORT,
        kind_reason="지원사업", posted_on=None, apply_start=None, apply_end=None,
    )  # fmt: skip
    return ParsedItem(**(base | kw))


async def test_upsert_sources_keeps_dashboard_enabled_flag(store):
    await store.upsert_sources([site(1), site(2, category="지자체")])
    async with store.engine.begin() as conn:
        await conn.execute(text("UPDATE source SET enabled = 0 WHERE id = 1"))
    await store.upsert_sources([site(1, org_name="새이름")])
    configs = await store.load_configs()
    assert [c.id for c in configs] == [2]
    assert (await store.load_configs(RunParams(source_ids=[1])))[0].org_name == "새이름"
    assert [c.id for c in await store.load_configs(RunParams(category="지자체"))] == [2]


async def test_upsert_announcements_counts_new_and_merges_dates(store):
    await store.upsert_sources([site()])
    run_id = await store.start_run_now(RunTrigger.CLI, RunParams())
    first = [item("1", posted_on=date(2026, 11, 1)), item("2"), item("2")]
    assert await store.upsert_announcements(1, run_id, first) == 2
    # 다시 보면 신규 0, 날짜가 None으로 와도 기존 값 유지
    again = [item("1", posted_on=None, apply_end=date(2026, 12, 1)), item("3")]
    assert await store.upsert_announcements(1, run_id, again) == 1
    async with store.engine.connect() as conn:
        row = (
            await conn.execute(
                text("SELECT posted_on, apply_end FROM announcement WHERE external_id = '1'")
            )
        ).one()
    assert row == ("2026-11-01", "2026-12-01")


async def test_discovered_on_is_only_set_for_new_rows(store):
    await store.upsert_sources([site()])
    run_id = await store.start_run_now(RunTrigger.CLI, RunParams())
    assert not await store.has_successful_crawl(1)
    await store.upsert_announcements(1, run_id, [item("1")], discovered_on=None)
    await store.upsert_announcements(
        1, run_id, [item("1"), item("2")], discovered_on=date(2026, 11, 25)
    )
    async with store.engine.connect() as conn:
        rows = dict(
            (await conn.execute(text("SELECT external_id, discovered_on FROM announcement"))).all()
        )
    assert rows == {"1": None, "2": "2026-11-25"}


async def test_record_result_updates_run_counters(store):
    await store.upsert_sources([site()])
    run_id = await store.start_run_now(RunTrigger.CLI, RunParams())
    now = utcnow()
    for status, new in [(ResultStatus.OK, 3), (ResultStatus.ERROR, 0), (ResultStatus.EMPTY, 0)]:
        await store.record_result(
            run_id,
            SourceOutcome(
                source_id=1, status=status, pages_fetched=1, items_found=new, items_new=new,
                started_at=now, finished_at=now, duration_ms=10,
                error_type=ErrorType.TIMEOUT if status is ResultStatus.ERROR else None,
            ),
        )  # fmt: skip
    run = await store.get_run(run_id)
    assert (run.done_sources, run.ok_count, run.error_count, run.empty_count, run.new_items) == (
        3, 1, 1, 1, 3,
    )  # fmt: skip


async def test_queue_claim_order_and_stale_recovery(store):
    assert await store.claim_next_run() is None
    a = await store.enqueue_run(RunTrigger.MANUAL, RunParams(region="경기", max_pages=1))
    b = await store.enqueue_run(RunTrigger.SCHEDULE, RunParams())
    assert await store.has_active_run()
    claimed = await store.claim_next_run()
    assert claimed.id == a and claimed.params == RunParams(region="경기", max_pages=1)
    assert (await store.get_run(a)).status == RunStatus.RUNNING
    assert (await store.claim_next_run()).id == b
    assert await store.fail_stale_runs() == 2
    assert (await store.get_run(a)).status == RunStatus.FAILED
    assert not await store.has_active_run()


async def test_reclassify_updates_changed_rows(store):
    await store.upsert_sources([site()])
    run_id = await store.start_run_now(RunTrigger.CLI, RunParams())
    await store.upsert_announcements(
        1,
        run_id,
        [item("1", title="공시송달 공고"), item("2", title="바우처 모집", kind_reason="바우처")],
    )
    assert await store.reclassify() == 1  # '공시송달' 행만 general로 바뀐다
    assert await store.reclassify() == 0
