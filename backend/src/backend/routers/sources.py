from collections import Counter
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import text

from backend.deps import SessionDep, TodayDep
from backend.queries import A, announcement_select, to_announcement
from backend.schemas import (
    CrawlResultOut,
    SourceDetail,
    SourceHealth,
    SourceList,
    SourceOut,
    SourcePatch,
)
from scrap_core.models import Source, utcnow

router = APIRouter(prefix="/sources", tags=["sources"])

HISTORY_SIZE = 10

# 게시판별 최근 수집 상태를 윈도 함수로 계산한다(별도 상태 테이블 없음).
_HEALTH_SQL = f"""
WITH ranked AS (
    SELECT r.*, ROW_NUMBER() OVER (
        PARTITION BY r.source_id ORDER BY r.finished_at DESC, r.id DESC
    ) AS rn
    FROM crawl_result r
),
recent AS (
    SELECT source_id,
           group_concat(status, ',' ORDER BY rn DESC) AS history,
           avg(status = 'ok') AS success_rate
    FROM ranked WHERE rn <= {HISTORY_SIZE}
    GROUP BY source_id
),
last_ok AS (
    SELECT source_id, max(finished_at) AS last_success_at
    FROM crawl_result WHERE status = 'ok' GROUP BY source_id
),
counts AS (
    SELECT source_id, count(*) AS n FROM announcement GROUP BY source_id
)
SELECT s.*,
       last.status AS last_status, last.error_type AS last_error_type,
       last.error_message AS last_error_message, last.finished_at AS last_crawled_at,
       last.items_found AS last_items_found,
       recent.history, recent.success_rate, last_ok.last_success_at,
       coalesce(counts.n, 0) AS announcement_count
FROM source s
LEFT JOIN ranked last ON last.source_id = s.id AND last.rn = 1
LEFT JOIN recent ON recent.source_id = s.id
LEFT JOIN last_ok ON last_ok.source_id = s.id
LEFT JOIN counts ON counts.source_id = s.id
"""


def _health(row: Any) -> SourceHealth:
    if not row["enabled"]:
        return SourceHealth.DISABLED
    if row["last_status"] is None:
        return SourceHealth.UNKNOWN
    return SourceHealth(row["last_status"])


def _parse_ts(value: Any) -> Any:
    # raw SQL 결과는 문자열이므로 UTC 표기를 붙여 pydantic이 aware datetime으로 읽게 한다.
    return f"{value}Z".replace(" ", "T") if isinstance(value, str) else value


def _to_source(row: Any) -> dict[str, Any]:
    data = dict(row)
    data["health"] = _health(row)
    data["history"] = row["history"].split(",") if row["history"] else []
    data["enabled"] = bool(row["enabled"])
    data["is_notice_board"] = bool(row["is_notice_board"])
    for key in ("last_crawled_at", "last_success_at"):
        data[key] = _parse_ts(data[key])
    return data


@router.get("")
async def list_sources(
    session: SessionDep,
    q: Annotated[str | None, Query(max_length=50)] = None,
    category: str | None = None,
    region: str | None = None,
    health: SourceHealth | None = None,
) -> SourceList:
    where, params = [], {}
    if q:
        where.append("(s.org_name LIKE :q OR s.board_name LIKE :q OR s.org_code LIKE :q)")
        params["q"] = f"%{q}%"
    if category:
        where.append("s.category = :category")
        params["category"] = category
    if region:
        where.append("s.region = :region")
        params["region"] = region
    sql = _HEALTH_SQL + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY s.id"
    rows = (await session.exec(text(sql), params=params)).mappings().all()

    items = [SourceOut.model_validate(_to_source(r)) for r in rows]
    summary = Counter(item.health for item in items)
    if health:
        items = [i for i in items if i.health is health]
    return SourceList(items=items, summary={h: summary.get(h, 0) for h in SourceHealth})


async def _get_source_row(session: SessionDep, source_id: int) -> Any:
    row = (
        (await session.exec(text(_HEALTH_SQL + " WHERE s.id = :id"), params={"id": source_id}))
        .mappings()
        .first()
    )
    if row is None:
        raise HTTPException(status_code=404, detail="게시판을 찾을 수 없습니다")
    return row


@router.get("/{source_id}")
async def get_source(session: SessionDep, today: TodayDep, source_id: int) -> SourceDetail:
    row = await _get_source_row(session, source_id)
    results = (
        await session.exec(
            text(
                "SELECT r.*, s.org_name, s.board_name FROM crawl_result r "
                "JOIN source s ON s.id = r.source_id WHERE r.source_id = :id "
                "ORDER BY r.finished_at DESC, r.id DESC LIMIT 20"
            ),
            params={"id": source_id},
        )
    ).mappings()
    announcements = (
        await session.exec(
            announcement_select().where(A.source_id == source_id).order_by(A.id.desc()).limit(10)
        )
    ).mappings()
    return SourceDetail.model_validate(
        _to_source(row)
        | {
            "recent_results": [
                CrawlResultOut.model_validate(
                    dict(r) | {"finished_at": _parse_ts(r["finished_at"])}
                )
                for r in results
            ],
            "recent_announcements": [to_announcement(a, today=today) for a in announcements],
        }
    )


@router.patch("/{source_id}")
async def update_source(session: SessionDep, source_id: int, patch: SourcePatch) -> SourceOut:
    source = await session.get(Source, source_id)
    if source is None:
        raise HTTPException(status_code=404, detail="게시판을 찾을 수 없습니다")
    source.enabled = patch.enabled
    source.updated_at = utcnow()
    session.add(source)
    await session.commit()
    return SourceOut.model_validate(_to_source(await _get_source_row(session, source_id)))
