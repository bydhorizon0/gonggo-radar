from datetime import date, timedelta
from enum import StrEnum
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import func, select

from backend.deps import SessionDep, TodayDep
from backend.queries import (
    A,
    announcement_filters,
    announcement_select,
    effective_date,
    to_announcement,
)
from backend.schemas import AnnouncementOut, AnnouncementPage, ApplyStatus, KindFilter

router = APIRouter(prefix="/announcements", tags=["announcements"])


class SortOrder(StrEnum):
    LATEST = "latest"
    DEADLINE = "deadline"


@router.get("")
async def list_announcements(
    session: SessionDep,
    today: TodayDep,
    q: Annotated[str | None, Query(max_length=100)] = None,
    kind: KindFilter = KindFilter.SUPPORT,
    category: str | None = None,
    region: str | None = None,
    source_id: int | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    status: ApplyStatus | None = None,
    sort: SortOrder = SortOrder.LATEST,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> AnnouncementPage:
    conds = announcement_filters(
        today=today, kind=kind, q=q, category=category, region=region, source_id=source_id,
        date_from=date_from, date_to=date_to, status=status,
    )  # fmt: skip
    base = announcement_select().where(*conds)
    total = (await session.exec(select(func.count()).select_from(base.subquery()))).one()[0]

    if sort is SortOrder.DEADLINE:
        order = (A.apply_end.is_(None), A.apply_end.asc(), A.id.desc())
    else:
        order = (effective_date().desc(), A.id.desc())
    rows = (
        await session.exec(base.order_by(*order).limit(size).offset((page - 1) * size))
    ).mappings()
    return AnnouncementPage(
        items=[to_announcement(r, today=today) for r in rows], total=total, page=page, size=size
    )


@router.get("/closing-soon")
async def closing_soon(
    session: SessionDep,
    today: TodayDep,
    days: Annotated[int, Query(ge=1, le=60)] = 7,
    kind: KindFilter = KindFilter.SUPPORT,
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
) -> list[AnnouncementOut]:
    conds = announcement_filters(today=today, kind=kind)
    stmt = (
        announcement_select()
        .where(*conds, A.apply_end >= today, A.apply_end <= today + timedelta(days=days))
        .order_by(A.apply_end.asc(), A.id.desc())
        .limit(limit)
    )
    rows = (await session.exec(stmt)).mappings()
    return [to_announcement(r, today=today) for r in rows]
