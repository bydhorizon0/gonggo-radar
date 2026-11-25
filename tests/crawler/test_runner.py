"""로컬 HTTP 서버를 대상으로 실제 Playwright 브라우저를 띄워 엔진 전체를 검증한다."""

import pytest
from sqlalchemy import text

from crawler.service import execute_run
from crawler.settings import CrawlerSettings
from crawler.sites.models import SiteConfig
from scrap_core.enums import FetchMode, RunStatus, RunTrigger
from scrap_core.run_params import RunParams

pytestmark = pytest.mark.browser


def make_sites(base: str) -> list[SiteConfig]:
    common = dict(org_code="t", category="유관기관", region="전국")
    return [
        SiteConfig(
            id=1, org_name="페이지 게시판", list_url=f"{base}/board/p{{no}}.html",
            detail_url=f"{base}/detail?seq={{id}}", list_selector="css=table.list > tbody > tr",
            title_selector="css=td:nth-of-type(2) > a", id_selector="css=td:nth-of-type(2) > a",
            id_attr="href", id_pattern=r"seq=([0-9]+)", **common,
        ),
        SiteConfig(
            id=2, org_name="JS 게시판", list_url=f"{base}/js_board.html",
            list_selector="css=#list > li.item", title_selector="css=a", id_selector="css=a",
            id_attr="onclick", id_pattern=r"goView\('([0-9]+)'", **common,
        ),
        SiteConfig(
            id=3, org_name="iframe 게시판", list_url=f"{base}/iframe_board.html",
            list_selector="xpath=//table/tbody/tr", title_selector="xpath=td[2]/a",
            id_selector="xpath=td[2]/a", id_attr="href", id_pattern=r"no=([0-9]+)",
            is_notice_board=True, **common,
        ),
        SiteConfig(
            id=4, org_name="API 게시판", list_url=f"{base}/api_p{{no}}.json",
            fetch_mode=FetchMode.API_GET, list_selector="data", title_selector="title",
            id_selector="idx", **common,
        ),
        SiteConfig(
            id=5, org_name="없는 페이지", list_url=f"{base}/missing.html",
            list_selector="css=tr", **common,
        ),
        SiteConfig(
            id=6, org_name="셀렉터 깨짐", list_url=f"{base}/board/p1.html",
            list_selector="css=table.renamed > tbody > tr", **common,
        ),
    ]  # fmt: skip


@pytest.fixture
def settings(tmp_path) -> CrawlerSettings:
    return CrawlerSettings(
        database_path=tmp_path / "test.db",
        crawl_max_pages=3,
        crawl_list_wait_sec=2,
        crawl_retries=0,
        crawl_source_timeout_sec=30,
    )


async def results_by_source(store, run_id):
    async with store.engine.connect() as conn:
        rows = await conn.execute(
            text(
                "SELECT source_id, status, error_type, pages_fetched, items_found, items_new "
                "FROM crawl_result WHERE run_id = :r ORDER BY source_id"
            ),
            {"r": run_id},
        )
        return {r.source_id: r for r in rows}


async def test_full_run_then_incremental_run(store, settings, site_url):
    await store.upsert_sources(make_sites(site_url))

    run1 = await store.start_run_now(RunTrigger.CLI, RunParams())
    assert await execute_run(settings, store, run1, RunParams()) is RunStatus.COMPLETED
    r = await results_by_source(store, run1)

    assert (r[1].status, r[1].pages_fetched, r[1].items_found) == ("ok", 3, 9)
    assert (r[2].status, r[2].items_found) == ("ok", 2)  # JS 렌더링 대기
    assert (r[3].status, r[3].items_found) == ("ok", 1)  # iframe fallback
    assert (r[4].status, r[4].items_found) == ("ok", 2)  # JSON API
    assert (r[5].status, r[5].error_type) == ("error", "http")
    assert (r[6].status, r[6].items_found) == ("empty", 0)

    run = await store.get_run(run1)
    assert (run.total_sources, run.done_sources, run.ok_count, run.new_items) == (6, 6, 4, 14)

    async with store.engine.connect() as conn:
        rows = (
            await conn.execute(
                text(
                    "SELECT source_id, external_id, url, kind, posted_on FROM announcement "
                    "WHERE source_id IN (1, 2) ORDER BY source_id, external_id"
                )
            )
        ).all()
    by_key = {(r.source_id, r.external_id): r for r in rows}
    assert by_key[(1, "9")].url == f"{site_url}/detail?seq=9"
    assert by_key[(1, "9")].posted_on == "2026-11-14"
    assert by_key[(2, "502")].kind == "general"  # 공시송달
    assert by_key[(2, "501")].url == f"{site_url}/js_board.html"  # 상세 URL 템플릿 없음 → 목록

    async with store.engine.connect() as conn:
        discovered = (
            await conn.execute(
                text("SELECT count(*) FROM announcement WHERE discovered_on IS NOT NULL")
            )
        ).scalar_one()
    assert discovered == 0  # 첫 수집(기준선)에서 본 공고는 발견일이 없다

    # 두 번째 실행: 1페이지가 모두 기존 공고라 1페이지만 보고 멈춘다
    run2 = await store.start_run_now(RunTrigger.CLI, RunParams(source_ids=[1]))
    await execute_run(settings, store, run2, RunParams(source_ids=[1]))
    r2 = await results_by_source(store, run2)
    assert (r2[1].pages_fetched, r2[1].items_new) == (1, 0)


def _board(ids: list[int]) -> str:
    rows = "".join(
        f'<tr><td><a href="/view?seq={i}">게시물 {i}</a></td><td></td></tr>' for i in ids
    )
    return f'<html><head><meta charset="utf-8"></head><body><table class="list"><tbody>{rows}</tbody></table></body></html>'


async def test_discovered_on_only_for_new_posts_on_first_page(store, tmp_path, tmp_site):
    """기준선(1페이지만 수집) 이후, 2페이지에서 처음 보는 옛 공고는 '오늘 발견'이 아니다."""
    base, root = tmp_site
    (root / "p1.html").write_text(_board([30, 29, 28]), encoding="utf-8")
    (root / "p2.html").write_text(_board([27, 26, 25]), encoding="utf-8")
    cfg = SiteConfig(
        id=9, org_code="t", org_name="게시판", category="유관기관", region="전국",
        list_url=f"{base}/p{{no}}.html", detail_url=f"{base}/view?seq={{id}}",
        list_selector="css=table.list > tbody > tr", title_selector="css=a",
        id_selector="css=a", id_attr="href", id_pattern=r"seq=([0-9]+)",
    )  # fmt: skip
    await store.upsert_sources([cfg])
    settings = CrawlerSettings(
        database_path=tmp_path / "x.db", crawl_list_wait_sec=1, crawl_retries=0
    )

    # 기준선: 1페이지만
    run1 = await store.start_run_now(RunTrigger.CLI, RunParams())
    await execute_run(settings, store, run1, RunParams(max_pages=1))

    # 새 글 31이 1페이지 맨 위에 올라옴 → 2페이지까지 내려감
    (root / "p1.html").write_text(_board([31, 30, 29]), encoding="utf-8")
    (root / "p2.html").write_text(_board([28, 27, 26]), encoding="utf-8")
    run2 = await store.start_run_now(RunTrigger.CLI, RunParams())
    await execute_run(settings, store, run2, RunParams(max_pages=2))

    async with store.engine.connect() as conn:
        rows = dict(
            (
                await conn.execute(
                    text("SELECT external_id, discovered_on FROM announcement WHERE source_id = 9")
                )
            ).all()
        )
    assert rows["31"] is not None  # 1페이지의 새 글 → 발견일 기록
    assert rows["27"] is None and rows["26"] is None  # 2페이지에서 처음 본 옛 글 → 보충
    assert rows["30"] is None  # 기준선 공고
