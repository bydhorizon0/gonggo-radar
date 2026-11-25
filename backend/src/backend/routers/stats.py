from datetime import date, timedelta
from enum import StrEnum
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import ColumnElement, case, func, select, text

from backend.deps import SessionDep, TodayDep
from backend.queries import A, S, announcement_filters, announcement_select, to_run
from backend.schemas import BreakdownItem, KindFilter, Overview, TimelinePoint
from scrap_core.enums import AnnouncementKind
from scrap_core.models import Announcement, CrawlRun, Source

router = APIRouter(prefix="/stats", tags=["stats"])


class BreakdownBy(StrEnum):
    REGION = "region"
    CATEGORY = "category"
    KIND = "kind"


def _count_if(condition: ColumnElement[bool]) -> ColumnElement[int]:
    return func.coalesce(func.sum(case((condition, 1), else_=0)), 0)


@router.get("/overview")
async def overview(
    session: SessionDep, today: TodayDep, kind: KindFilter = KindFilter.SUPPORT
) -> Overview:
    base = announcement_select().where(*announcement_filters(today=today, kind=kind)).subquery()
    week_ago = today - timedelta(days=6)
    total, new_today, new_7d, open_now = (
        await session.exec(
            select(
                func.count(),
                _count_if(base.c.effective_on == today),
                _count_if(base.c.effective_on >= week_ago),
                _count_if(base.c.apply_end >= today),
            ).select_from(base)
        )
    ).one()

    all_count, support_count = (
        await session.exec(
            select(func.count(), _count_if(A.kind == AnnouncementKind.SUPPORT.value)).select_from(
                Announcement.__table__  # type: ignore[attr-defined]
            )
        )
    ).one()
    sources_total, sources_enabled = (
        await session.exec(
            select(func.count(), _count_if(S.enabled.is_(True))).select_from(
                Source.__table__  # type: ignore[attr-defined]
            )
        )
    ).one()
    sources_ok = (
        await session.exec(
            text(
                "SELECT count(*) FROM source s JOIN ("
                "  SELECT source_id, status, ROW_NUMBER() OVER ("
                "    PARTITION BY source_id ORDER BY finished_at DESC, id DESC) AS rn"
                "  FROM crawl_result) r ON r.source_id = s.id AND r.rn = 1 "
                "WHERE s.enabled AND r.status = 'ok'"
            )
        )
    ).scalar_one()
    last_run = (
        await session.exec(
            select(CrawlRun)
            .where(CrawlRun.finished_at.is_not(None))  # type: ignore[union-attr]
            .order_by(CrawlRun.id.desc())  # type: ignore[union-attr]
            .limit(1)
        )
    ).first()
    run = last_run[0] if last_run else None
    return Overview(
        total=total,
        new_today=new_today,
        new_7d=new_7d,
        open_now=open_now,
        support_ratio=support_count / all_count if all_count else None,
        sources_enabled=sources_enabled,
        sources_total=sources_total,
        sources_ok=sources_ok,
        last_run=to_run(run) if run else None,
        last_crawled_at=run.finished_at if run else None,
    )


@router.get("/timeline")
async def timeline(
    session: SessionDep,
    today: TodayDep,
    days: Annotated[int, Query(ge=7, le=180)] = 30,
    kind: KindFilter = KindFilter.SUPPORT,
) -> list[TimelinePoint]:
    """일별 게시 공고 수. 빈 날짜는 0으로 채운다."""
    start = today - timedelta(days=days - 1)
    base = (
        announcement_select()
        .where(*announcement_filters(today=today, kind=kind, date_from=start, date_to=today))
        .subquery()
    )
    rows = await session.exec(
        select(base.c.effective_on, func.count()).group_by(base.c.effective_on)
    )
    counts = {date.fromisoformat(str(day)): n for day, n in rows}
    return [
        TimelinePoint(
            date=start + timedelta(days=i), count=counts.get(start + timedelta(days=i), 0)
        )
        for i in range(days)
    ]


@router.get("/breakdown")
async def breakdown(
    session: SessionDep,
    today: TodayDep,
    by: BreakdownBy = BreakdownBy.REGION,
    kind: KindFilter = KindFilter.SUPPORT,
    days: Annotated[int | None, Query(ge=1, le=365)] = None,
) -> list[BreakdownItem]:
    date_from = today - timedelta(days=days - 1) if days else None
    base = (
        announcement_select()
        .where(*announcement_filters(today=today, kind=kind, date_from=date_from))
        .subquery()
    )
    key = {
        BreakdownBy.REGION: base.c.region,
        BreakdownBy.CATEGORY: base.c.category,
        BreakdownBy.KIND: base.c.kind,
    }[by]
    rows = await session.exec(
        select(key, func.count().label("n")).group_by(key).order_by(func.count().desc())
    )
    return [BreakdownItem(key=str(k), count=n) for k, n in rows]
