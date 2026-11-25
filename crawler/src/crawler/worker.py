"""작업 큐 워커: 대시보드가 넣은 queued run을 가져가 실행하고, 설정 시 주기 실행도 한다."""

import asyncio
import contextlib
import logging
import signal
import time

from crawler.service import execute_run
from crawler.settings import CrawlerSettings
from crawler.store import Store
from scrap_core.db import init_db, make_engine
from scrap_core.enums import RunTrigger
from scrap_core.run_params import RunParams

log = logging.getLogger(__name__)


def _cancel_on_signals() -> None:
    """SIGTERM/SIGINT를 받으면 메인 태스크를 취소한다.

    Docker가 컨테이너를 멈출 때 보내는 SIGTERM에도 진행 중인 run을 'failed'로 정리하고
    브라우저를 닫은 뒤 종료하기 위해서다(기본 동작은 정리 없이 즉시 종료).
    """
    loop = asyncio.get_running_loop()
    task = asyncio.current_task()
    if task is None:
        return
    for sig in (signal.SIGTERM, signal.SIGINT):
        with contextlib.suppress(NotImplementedError, RuntimeError):  # Windows 등
            loop.add_signal_handler(sig, task.cancel)


async def run_worker(settings: CrawlerSettings) -> None:
    _cancel_on_signals()
    engine = make_engine(settings.database_path)
    await init_db(engine)
    store = Store(engine)
    if stale := await store.fail_stale_runs():
        log.warning("중단된 run %d건을 failed로 정리했습니다", stale)

    interval = settings.crawl_schedule_minutes * 60
    next_due = time.monotonic() + interval if interval else None
    log.info(
        "워커 시작 (DB=%s, 동시성=%d, 주기=%s)",
        settings.database_path,
        settings.crawl_concurrency,
        f"{settings.crawl_schedule_minutes}분" if interval else "끔",
    )
    try:
        while True:
            claimed = await store.claim_next_run()
            if claimed is not None:
                log.info("run #%d 시작 (%s, %s)", claimed.id, claimed.trigger, claimed.params)
                status = await execute_run(settings, store, claimed.id, claimed.params)
                run = await store.get_run(claimed.id)
                log.info(
                    "run #%d %s: 성공 %d / 0건 %d / 오류 %d, 신규 공고 %d",
                    run.id, status, run.ok_count, run.empty_count, run.error_count, run.new_items,
                )  # fmt: skip
                continue
            if next_due is not None and time.monotonic() >= next_due:
                if not await store.has_active_run():
                    run_id = await store.enqueue_run(RunTrigger.SCHEDULE, RunParams())
                    log.info("주기 실행 run #%d를 큐에 넣었습니다", run_id)
                next_due = time.monotonic() + interval
            await asyncio.sleep(settings.worker_poll_sec)
    finally:
        await engine.dispose()
