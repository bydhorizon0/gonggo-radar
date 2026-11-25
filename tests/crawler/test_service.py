"""수집 실행이 중간에 취소돼도 run이 'running'으로 남지 않는지 확인한다."""

import asyncio

import pytest

from crawler import service
from crawler.settings import CrawlerSettings
from crawler.sites.models import SiteConfig
from scrap_core.enums import RunStatus, RunTrigger
from scrap_core.run_params import RunParams


class _FakeBrowser:
    def __init__(self, *_args, **_kwargs) -> None:
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_exc) -> None:
        return None


@pytest.fixture
def slow_runner(monkeypatch):
    """브라우저를 띄우지 않고, 수집이 오래 걸리는 상황을 흉내 낸다."""
    started = asyncio.Event()

    async def slow_run(self, run_id, configs, *, max_pages):
        started.set()
        await asyncio.sleep(60)

    monkeypatch.setattr(service, "BrowserPool", _FakeBrowser)
    monkeypatch.setattr(service.CrawlRunner, "run", slow_run)
    return started


async def test_cancelled_run_is_marked_failed(store, tmp_path, slow_runner):
    await store.upsert_sources(
        [
            SiteConfig(
                id=1, org_code="t", org_name="t", category="유관기관", region="전국",
                list_url="https://ex.kr/l?p={no}", list_selector="css=tr",
            )
        ]
    )  # fmt: skip
    run_id = await store.start_run_now(RunTrigger.CLI, RunParams())
    task = asyncio.create_task(
        service.execute_run(
            CrawlerSettings(database_path=tmp_path / "x.db"), store, run_id, RunParams()
        )
    )
    await asyncio.wait_for(slow_runner.wait(), timeout=5)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    run = await store.get_run(run_id)
    assert run.status == RunStatus.FAILED
    assert run.finished_at is not None
    assert "중단" in (run.error_message or "")
