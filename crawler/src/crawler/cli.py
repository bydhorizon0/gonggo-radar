"""크롤러 CLI: `uv run crawler --help`"""

import asyncio
import json
import logging
import time
from collections import Counter
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.logging import RichHandler
from rich.progress import BarColumn, MofNCompleteColumn, Progress, TextColumn, TimeElapsedColumn
from rich.table import Table

from crawler.service import execute_run
from crawler.settings import CrawlerSettings
from crawler.sites.importer import load_csv
from crawler.sites.models import SiteConfig
from crawler.store import SourceOutcome, Store
from crawler.worker import run_worker
from scrap_core.db import init_db, make_engine
from scrap_core.enums import ResultStatus, RunTrigger
from scrap_core.run_params import RunParams

SAMPLE_SITES = Path(__file__).resolve().parents[2] / "seeds" / "sample_sites.json"

app = typer.Typer(help="공공기관 지원사업 공고 비동기 크롤러", no_args_is_help=True)
console = Console()


def _setup_logging(verbose: bool) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(message)s",
        handlers=[RichHandler(console=console, show_path=False, rich_tracebacks=True)],
    )
    for noisy in ("sqlalchemy", "aiosqlite", "asyncio"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


async def _open_store(settings: CrawlerSettings) -> Store:
    engine = make_engine(settings.database_path)
    await init_db(engine)
    return Store(engine)


@app.callback()
def main(verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False) -> None:
    _setup_logging(verbose)


@app.command("import-csv")
def import_csv(path: Path) -> None:
    """레거시 사이트 테이블 덤프(CSV)를 정규화해 source 테이블에 upsert한다."""
    report = load_csv(path)

    async def _run() -> None:
        store = await _open_store(CrawlerSettings())
        await store.upsert_sources(report.configs)
        await store.engine.dispose()

    asyncio.run(_run())
    table = Table(title=f"import 결과: {path.name}")
    for col in ("분류", "활성", "비활성"):
        table.add_column(col)
    by_cat = Counter((c.category.value, c.enabled) for c in report.configs)
    for cat in sorted({c for c, _ in by_cat}):
        table.add_row(cat, str(by_cat[(cat, True)]), str(by_cat[(cat, False)]))
    table.add_row("[b]합계", f"[b]{report.enabled}", f"[b]{report.disabled}")
    console.print(table)
    for seq, reason in report.skipped:
        console.print(f"[yellow]건너뜀[/] site_seq={seq}: {reason}")


@app.command()
def seed(path: Path = SAMPLE_SITES) -> None:
    """레포에 포함된 샘플 사이트 설정(JSON)을 source 테이블에 넣는다."""
    configs = [SiteConfig.model_validate(x) for x in json.loads(path.read_text("utf-8"))]

    async def _run() -> None:
        store = await _open_store(CrawlerSettings())
        await store.upsert_sources(configs)
        await store.engine.dispose()

    asyncio.run(_run())
    console.print(f"샘플 사이트 {len(configs)}개를 등록했습니다.")


@app.command("export-sample")
def export_sample(
    ids: Annotated[list[int], typer.Argument(help="내보낼 source id 목록")],
    out: Path = SAMPLE_SITES,
) -> None:
    """DB의 사이트 설정 일부를 샘플 JSON으로 내보낸다(레포 공개용)."""

    async def _run() -> list[SiteConfig]:
        store = await _open_store(CrawlerSettings())
        configs = await store.load_configs(RunParams(source_ids=ids))
        await store.engine.dispose()
        return configs

    configs = asyncio.run(_run())
    out.parent.mkdir(parents=True, exist_ok=True)
    # 원본 DB의 내부 비고(note)는 공개 샘플에 넣지 않는다.
    rows = [c.model_dump(mode="json", exclude={"note"}) for c in configs]
    out.write_text(
        json.dumps(rows, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    console.print(f"{len(configs)}개 → {out}")


@app.command()
def bootstrap(
    csv_path: Annotated[Path | None, typer.Option("--csv")] = None,
    initial_run: Annotated[
        bool, typer.Option(help="실행 이력이 없으면 첫 수집을 큐에 넣는다")
    ] = True,
) -> None:
    """빈 DB를 준비한다(Docker 시작 시 사용).

    source 테이블이 비어 있으면 CSV(마운트돼 있을 때) 또는 레포의 샘플로 채우고,
    실행 이력이 없으면 첫 수집을 큐에 넣어 대시보드가 곧바로 데이터를 갖게 한다.
    """

    async def _state() -> tuple[int, bool]:
        store = await _open_store(CrawlerSettings())
        n = await store.count_sources()
        has_runs = await store.has_any_run()
        await store.engine.dispose()
        return n, has_runs

    sources, has_runs = asyncio.run(_state())
    if sources > 0:
        console.print(f"source 테이블에 이미 {sources}개가 있습니다.")
    elif csv_path and csv_path.exists():
        import_csv(csv_path)
    else:
        seed(SAMPLE_SITES)

    if initial_run and not has_runs:

        async def _enqueue() -> int:
            store = await _open_store(CrawlerSettings())
            run_id = await store.enqueue_run(RunTrigger.SCHEDULE, RunParams())
            await store.engine.dispose()
            return run_id

        console.print(f"첫 수집 run #{asyncio.run(_enqueue())}을 큐에 넣었습니다.")


@app.command()
def run(
    category: Annotated[str | None, typer.Option(help="지자체/중앙부처/유관기관/통합포털")] = None,
    region: Annotated[str | None, typer.Option(help="시도 약칭 (예: 경기)")] = None,
    source: Annotated[
        list[int] | None, typer.Option(help="특정 source id (여러 번 지정 가능)")
    ] = None,
    limit: Annotated[int | None, typer.Option(min=1)] = None,
    max_pages: Annotated[int | None, typer.Option(min=1, max=10)] = None,
    concurrency: Annotated[int | None, typer.Option(min=1, max=64)] = None,
) -> None:
    """수집을 바로 실행하고 결과 요약을 출력한다."""
    settings = CrawlerSettings()
    if concurrency:
        settings = settings.model_copy(update={"crawl_concurrency": concurrency})
    params = RunParams(
        category=category, region=region, source_ids=source, limit=limit, max_pages=max_pages
    )
    outcomes: list[tuple[SiteConfig, SourceOutcome]] = []

    async def _run() -> None:
        store = await _open_store(settings)
        run_id = await store.start_run_now(RunTrigger.CLI, params)
        with Progress(
            TextColumn("[bold]run #{task.fields[run_id]}"),
            BarColumn(),
            MofNCompleteColumn(),
            TextColumn("신규 {task.fields[new]}건 · 오류 {task.fields[errors]}"),
            TimeElapsedColumn(),
            console=console,
        ) as progress:
            task = progress.add_task("crawl", total=None, run_id=run_id, new=0, errors=0)

            def on_start(configs: list[SiteConfig]) -> None:
                progress.update(task, total=len(configs))

            def on_progress(cfg: SiteConfig, outcome: SourceOutcome) -> None:
                outcomes.append((cfg, outcome))
                fields = progress.tasks[0].fields
                progress.update(
                    task,
                    advance=1,
                    new=fields["new"] + outcome.items_new,
                    errors=fields["errors"] + (outcome.status is ResultStatus.ERROR),
                )

            await execute_run(
                settings, store, run_id, params, on_start=on_start, on_progress=on_progress
            )
        await store.engine.dispose()

    started = time.perf_counter()
    asyncio.run(_run())
    _print_summary(outcomes, time.perf_counter() - started)


def _print_summary(outcomes: list[tuple[SiteConfig, SourceOutcome]], elapsed: float) -> None:
    if not outcomes:
        console.print("[yellow]수집 대상이 없습니다. import-csv 또는 seed를 먼저 실행하세요.")
        return
    statuses = Counter(o.status for _, o in outcomes)
    total = len(outcomes)
    summary = Table(title="수집 요약", show_header=False)
    summary.add_row("대상 사이트", str(total))
    summary.add_row(
        "성공", f"{statuses[ResultStatus.OK]} ({statuses[ResultStatus.OK] / total:.0%})"
    )
    summary.add_row("0건", str(statuses[ResultStatus.EMPTY]))
    summary.add_row("오류", str(statuses[ResultStatus.ERROR]))
    summary.add_row("수집 공고", str(sum(o.items_found for _, o in outcomes)))
    summary.add_row("신규 공고", str(sum(o.items_new for _, o in outcomes)))
    summary.add_row("소요 시간", f"{elapsed:.1f}s")
    console.print(summary)

    errors = Counter(o.error_type for _, o in outcomes if o.error_type)
    if errors:
        console.print("오류 유형: " + ", ".join(f"{k}={v}" for k, v in errors.most_common()))


@app.command()
def worker() -> None:
    """작업 큐를 폴링하며 대시보드에서 요청한 수집을 실행한다."""
    try:
        asyncio.run(run_worker(CrawlerSettings()))
    except KeyboardInterrupt, asyncio.CancelledError:
        console.print("워커를 종료합니다.")


@app.command()
def reclassify() -> None:
    """현재 분류 규칙으로 저장된 공고를 다시 분류한다."""

    async def _run() -> int:
        store = await _open_store(CrawlerSettings())
        changed = await store.reclassify()
        await store.engine.dispose()
        return changed

    console.print(f"분류가 바뀐 공고: {asyncio.run(_run())}건")
