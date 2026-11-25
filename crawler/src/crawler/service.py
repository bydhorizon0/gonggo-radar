"""수집 실행 한 건(run)의 전체 흐름: 대상 선정 → 브라우저 기동 → 동시 수집 → 마감."""

import asyncio
import logging
from collections.abc import Callable

from crawler.engine.browser import BrowserPool
from crawler.engine.runner import CrawlRunner, ProgressCallback
from crawler.settings import CrawlerSettings
from crawler.sites.models import SiteConfig
from crawler.store import Store
from scrap_core.enums import RunStatus
from scrap_core.run_params import RunParams

log = logging.getLogger(__name__)


async def execute_run(
    settings: CrawlerSettings,
    store: Store,
    run_id: int,
    params: RunParams,
    *,
    on_start: Callable[[list[SiteConfig]], None] | None = None,
    on_progress: ProgressCallback | None = None,
) -> RunStatus:
    try:
        configs = await store.load_configs(params)
        await store.set_run_total(run_id, len(configs))
        if on_start:
            on_start(configs)
        if configs:
            async with BrowserPool(settings) as browser:
                runner = CrawlRunner(settings, store, browser, on_progress=on_progress)
                await runner.run(
                    run_id, configs, max_pages=params.max_pages or settings.crawl_max_pages
                )
    except asyncio.CancelledError:
        await asyncio.shield(
            store.finish_run(run_id, RunStatus.FAILED, "수집이 중단됨 (워커 종료)")
        )
        raise
    except Exception as exc:
        log.exception("run %s 실패", run_id)
        await store.finish_run(run_id, RunStatus.FAILED, f"{type(exc).__name__}: {exc}")
        return RunStatus.FAILED
    await store.finish_run(run_id, RunStatus.COMPLETED)
    return RunStatus.COMPLETED
