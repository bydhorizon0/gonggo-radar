"""여러 게시판을 비동기로 동시에 수집한다.

동시성 제어
- 전역 세마포어: 동시에 열린 브라우저 컨텍스트 수(CRAWL_CONCURRENCY)를 제한한다.
- 호스트별 세마포어: 한 기관 서버에 몰리지 않도록 같은 호스트에 대한 동시 요청을 제한한다.
- 소스별 타임아웃: 한 사이트가 오래 걸려도 전체 실행을 막지 않는다.
"""

import asyncio
import logging
import time
from collections import defaultdict
from collections.abc import Callable
from contextlib import nullcontext
from datetime import date, datetime
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from crawler.engine.browser import BrowserPool
from crawler.engine.extract import ParsedItem, to_parsed_item
from crawler.engine.fetchers import (
    FetchError,
    classify_exception,
    fetch_api_page,
    fetch_html_page,
    with_retry,
)
from crawler.engine.pagination import is_paginated, render_page_url
from crawler.engine.parser import RawItem
from crawler.settings import CrawlerSettings
from crawler.sites.models import SiteConfig
from crawler.store import SourceOutcome, Store
from scrap_core.enums import ErrorType, FetchMode, ResultStatus
from scrap_core.models import utcnow

log = logging.getLogger(__name__)
KST = ZoneInfo("Asia/Seoul")

ProgressCallback = Callable[[SiteConfig, SourceOutcome], None]


def today_kst() -> date:
    return datetime.now(KST).date()


class CrawlRunner:
    def __init__(
        self,
        settings: CrawlerSettings,
        store: Store,
        browser: BrowserPool,
        *,
        on_progress: ProgressCallback | None = None,
    ) -> None:
        self.settings = settings
        self.store = store
        self.browser = browser
        self.on_progress = on_progress
        self._global = asyncio.Semaphore(settings.crawl_concurrency)
        self._hosts: defaultdict[str, asyncio.Semaphore] = defaultdict(
            lambda: asyncio.Semaphore(settings.crawl_per_host)
        )

    async def run(self, run_id: int, configs: list[SiteConfig], *, max_pages: int) -> None:
        async with asyncio.TaskGroup() as tg:
            for cfg in configs:
                tg.create_task(self._crawl_source(run_id, cfg, max_pages))

    async def _crawl_source(self, run_id: int, cfg: SiteConfig, max_pages: int) -> None:
        host = urlsplit(cfg.list_url).hostname or "?"
        async with self._hosts[host], self._global:
            started_at, t0 = utcnow(), time.perf_counter()
            stats = {"pages": 0, "found": 0, "new": 0}
            error: FetchError | None = None
            try:
                async with asyncio.timeout(self.settings.crawl_source_timeout_sec):
                    await self._collect(run_id, cfg, max_pages, stats)
            except TimeoutError:
                error = FetchError(ErrorType.TIMEOUT, "사이트 전체 수집 시간 초과")
            except Exception as exc:
                error = classify_exception(exc)
                log.debug("source %s 실패: %s", cfg.id, error.message)

            if error is not None and stats["found"] == 0:
                status = ResultStatus.ERROR
            elif stats["found"] > 0:
                status = ResultStatus.OK  # 2페이지에서 실패해도 1페이지 결과가 있으면 정상
            else:
                status = ResultStatus.EMPTY
            outcome = SourceOutcome(
                source_id=cfg.id,
                status=status,
                pages_fetched=stats["pages"],
                items_found=stats["found"],
                items_new=stats["new"],
                started_at=started_at,
                finished_at=utcnow(),
                duration_ms=int((time.perf_counter() - t0) * 1000),
                error_type=error.error_type if error and status is ResultStatus.ERROR else None,
                error_message=error.message if error else None,
            )
        await self.store.record_result(run_id, outcome)
        if self.on_progress:
            self.on_progress(cfg, outcome)

    async def _collect(
        self, run_id: int, cfg: SiteConfig, max_pages: int, stats: dict[str, int]
    ) -> None:
        today = today_kst()
        # 처음 성공하는 수집은 '기준선'이다. 그때 본 공고는 오늘 새로 올라온 게 아니므로
        # 발견일을 남기지 않는다. 기준선 이후에도 새 글은 목록 1페이지에 올라오므로,
        # 2페이지부터 처음 보는 공고는 과거분 보충으로 보고 발견일을 남기지 않는다.
        baseline_done = await self.store.has_successful_crawl(cfg.id)
        pages = max_pages if is_paginated(cfg.list_url) else 1
        previous_ids: frozenset[str] | None = None

        async def fetch(url: str) -> list[RawItem]:
            if cfg.fetch_mode is FetchMode.HTML:
                return await fetch_html_page(
                    ctx, cfg, url, list_wait_sec=self.settings.crawl_list_wait_sec
                )
            return await fetch_api_page(self.browser.request, cfg, url)

        use_browser = cfg.fetch_mode is FetchMode.HTML
        async with self.browser.context() if use_browser else nullcontext() as ctx:
            for page_no in range(1, pages + 1):
                url = render_page_url(cfg.list_url, page_no)
                raws = await with_retry(lambda u=url: fetch(u), retries=self.settings.crawl_retries)
                stats["pages"] += 1
                if not raws:
                    break
                items: list[ParsedItem] = [
                    to_parsed_item(r, cfg, page_url=url, today=today) for r in raws
                ]
                ids = frozenset(i.external_id for i in items)
                if ids == previous_ids:
                    break  # 페이지 파라미터를 무시하는 사이트: 같은 목록이 반복된다
                previous_ids = ids
                new = await self.store.upsert_announcements(
                    cfg.id,
                    run_id,
                    items,
                    discovered_on=today if baseline_done and page_no == 1 else None,
                )
                stats["found"] += len(ids)
                stats["new"] += new
                if new == 0:
                    break  # 증분 수집: 이미 다 아는 공고뿐이면 다음 페이지는 볼 필요 없다
