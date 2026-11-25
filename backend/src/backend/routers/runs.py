import asyncio
from collections.abc import AsyncIterable
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query, Request, status
from fastapi.sse import EventSourceResponse, ServerSentEvent
from sqlalchemy import func, select, text
from sqlmodel.ext.asyncio.session import AsyncSession

from backend.deps import SessionDep, SessionFactoryDep
from backend.queries import to_run
from backend.routers.sources import _parse_ts
from backend.schemas import BreakdownItem, CrawlResultOut, RunDetail, RunOut
from scrap_core.enums import RunStatus, RunTrigger
from scrap_core.models import CrawlResult, CrawlRun
from scrap_core.run_params import RunParams

router = APIRouter(prefix="/runs", tags=["runs"])

_FINISHED = {RunStatus.COMPLETED, RunStatus.FAILED}
_SSE_BATCH = 200
_RESULTS_SQL = (
    "SELECT r.*, s.org_name, s.board_name FROM crawl_result r "
    "JOIN source s ON s.id = r.source_id WHERE r.run_id = :run_id"
)


async def _get_run(session: AsyncSession, run_id: int) -> CrawlRun:
    run = await session.get(CrawlRun, run_id, populate_existing=True)
    if run is None:
        raise HTTPException(status_code=404, detail="실행 이력을 찾을 수 없습니다")
    return run


def _to_result(row: Any) -> CrawlResultOut:
    return CrawlResultOut.model_validate(dict(row) | {"finished_at": _parse_ts(row["finished_at"])})


@router.get("")
async def list_runs(
    session: SessionDep, limit: Annotated[int, Query(ge=1, le=100)] = 20
) -> list[RunOut]:
    stmt = select(CrawlRun).order_by(CrawlRun.id.desc()).limit(limit)  # type: ignore[union-attr]
    return [to_run(r) for r in (await session.exec(stmt)).scalars()]


@router.post("", status_code=status.HTTP_202_ACCEPTED)
async def create_run(session: SessionDep, params: RunParams | None = None) -> RunOut:
    """수집 실행을 큐에 넣는다. 실제 실행은 크롤러 워커가 가져가서 한다."""
    active = (
        await session.exec(
            select(func.count()).where(
                CrawlRun.status.in_([RunStatus.QUEUED, RunStatus.RUNNING])  # type: ignore[attr-defined]
            )
        )
    ).scalar_one()
    if active:
        raise HTTPException(status_code=409, detail="이미 대기 중이거나 실행 중인 수집이 있습니다")
    run = CrawlRun(
        status=RunStatus.QUEUED,
        trigger=RunTrigger.MANUAL,
        params=(params or RunParams()).model_dump(exclude_none=True),
    )
    session.add(run)
    await session.commit()
    await session.refresh(run)
    return to_run(run)


@router.get("/{run_id}")
async def get_run(session: SessionDep, run_id: int) -> RunDetail:
    run = await _get_run(session, run_id)
    rows = await session.exec(
        select(CrawlResult.error_type, func.count())
        .where(CrawlResult.run_id == run_id, CrawlResult.error_type.is_not(None))  # type: ignore[union-attr]
        .group_by(CrawlResult.error_type)
        .order_by(func.count().desc())
    )
    return RunDetail(
        **to_run(run).model_dump(),
        error_types=[BreakdownItem(key=k, count=n) for k, n in rows],
    )


@router.get("/{run_id}/results")
async def get_run_results(
    session: SessionDep, run_id: int, status: str | None = None
) -> list[CrawlResultOut]:
    await _get_run(session, run_id)
    sql, params = _RESULTS_SQL, {"run_id": run_id}
    if status:
        sql += " AND r.status = :status"
        params["status"] = status
    rows = (await session.exec(text(sql + " ORDER BY r.id"), params=params)).mappings()
    return [_to_result(r) for r in rows]


def _last_result_id(request: Request) -> int:
    """재연결한 EventSource가 보내는 Last-Event-ID(`r123`)에서 이어서 보낼 위치를 읽는다."""
    raw = request.headers.get("last-event-id", "")
    return int(raw[1:]) if raw.startswith("r") and raw[1:].isdigit() else 0


@router.get("/{run_id}/events", response_class=EventSourceResponse)
async def run_events(
    request: Request, factory: SessionFactoryDep, run_id: int
) -> AsyncIterable[ServerSentEvent]:
    """실행 진행 상황 스트림.

    - `progress`: run 카운터가 바뀔 때마다 RunOut
    - `result`  : 새로 끝난 게시판 결과(CrawlResultOut). id=`r{결과 id}`로 재연결 시 이어 받는다.
    - `done`    : 실행 종료 시 최종 RunOut, 이후 스트림 종료
    """
    async with factory() as session:
        await _get_run(session, run_id)

    poll = request.app.state.settings.sse_poll_sec
    last_result_id = _last_result_id(request)
    last_snapshot: tuple[Any, ...] | None = None
    while not await request.is_disconnected():
        async with factory() as session:
            # run을 먼저 읽는다: 결과는 run 종료 전에 모두 기록되므로, 여기서 종료 상태를
            # 봤다면 아래 조회로 남은 결과를 빠짐없이 가져올 수 있다.
            run = to_run(await _get_run(session, run_id))
            rows = (
                (
                    await session.exec(
                        text(_RESULTS_SQL + " AND r.id > :after ORDER BY r.id LIMIT :limit"),
                        params={"run_id": run_id, "after": last_result_id, "limit": _SSE_BATCH},
                    )
                )
                .mappings()
                .all()
            )
        for row in rows:
            last_result_id = row["id"]
            yield ServerSentEvent(data=_to_result(row), event="result", id=f"r{row['id']}")
        if len(rows) == _SSE_BATCH:
            continue  # 밀린 결과가 더 있으면 기다리지 않고 바로 이어서 보낸다

        snapshot = (run.status, run.done_sources, run.total_sources, run.new_items)
        if snapshot != last_snapshot:
            last_snapshot = snapshot
            yield ServerSentEvent(data=run, event="progress")
        if run.status in _FINISHED:
            yield ServerSentEvent(data=run, event="done")
            return
        await asyncio.sleep(poll)
