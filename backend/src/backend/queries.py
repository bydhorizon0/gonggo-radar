"""라우터들이 공유하는 쿼리 조각과 행 → 스키마 변환."""

from collections.abc import Mapping
from datetime import date, timedelta
from typing import Any

from sqlalchemy import ColumnElement, Date, Integer, Select, column, func, select, text
from sqlalchemy.sql import and_, or_

from backend.schemas import AnnouncementOut, ApplyStatus, KindFilter, RunOut
from scrap_core.models import Announcement, CrawlRun, Source

A = Announcement.__table__.c  # type: ignore[attr-defined]
S = Source.__table__.c  # type: ignore[attr-defined]


def effective_date() -> ColumnElement[date]:
    """게시일. 목록에 날짜가 없으면 증분 수집에서 발견된 날로 대신한다(기준선 공고는 NULL)."""
    return func.coalesce(A.posted_on, A.discovered_on, type_=Date)


def announcement_select() -> Select[Any]:
    return select(
        A.id, A.title, A.url, A.kind, A.kind_reason, A.posted_on, A.apply_start, A.apply_end,
        A.first_seen_at, A.source_id, effective_date().label("effective_on"),
        S.org_name, S.board_name, S.category, S.region,
    ).join(Source, S.id == A.source_id)  # fmt: skip


def _fts_phrase(term: str) -> str:
    return '"' + term.replace('"', '""') + '"'


def search_condition(q: str) -> ColumnElement[bool] | None:
    """3자 이상 단어는 FTS5 trigram 인덱스로, 짧은 단어는 LIKE로 찾는다(AND 결합)."""
    terms = [t for t in q.split() if t]
    if not terms:
        return None
    conditions: list[ColumnElement[bool]] = []
    fts_terms = [t for t in terms if len(t) >= 3]
    if fts_terms:
        fts = (
            text("SELECT rowid FROM announcement_fts WHERE announcement_fts MATCH :fts")
            .bindparams(fts=" AND ".join(_fts_phrase(t) for t in fts_terms))
            .columns(column("rowid", Integer))
        )
        conditions.append(A.id.in_(fts))
    for term in (t for t in terms if len(t) < 3):
        escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        conditions.append(A.title.like(f"%{escaped}%", escape="\\"))
    return and_(*conditions)


def announcement_filters(
    *,
    today: date,
    kind: KindFilter = KindFilter.SUPPORT,
    q: str | None = None,
    category: str | None = None,
    region: str | None = None,
    source_id: int | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    status: ApplyStatus | None = None,
) -> list[ColumnElement[bool]]:
    conds: list[ColumnElement[bool]] = []
    if kind is not KindFilter.ALL:
        conds.append(A.kind == kind.value)
    if q and (cond := search_condition(q)) is not None:
        conds.append(cond)
    if category:
        conds.append(S.category == category)
    if region:
        conds.append(S.region == region)
    if source_id:
        conds.append(A.source_id == source_id)
    if date_from:
        conds.append(effective_date() >= date_from)
    if date_to:
        conds.append(effective_date() <= date_to)
    if status is ApplyStatus.OPEN:
        conds.append(A.apply_end >= today)
        conds.append(or_(A.apply_start.is_(None), A.apply_start <= today))
    elif status is ApplyStatus.CLOSED:
        conds.append(A.apply_end < today)
    elif status is ApplyStatus.UNKNOWN:
        conds.append(A.apply_end.is_(None))
    return conds


def to_announcement(row: Mapping[str, Any], *, today: date) -> AnnouncementOut:
    effective = row["effective_on"]
    effective_on = date.fromisoformat(effective) if isinstance(effective, str) else effective
    return AnnouncementOut(
        id=row["id"],
        title=row["title"],
        url=row["url"],
        kind=row["kind"],
        kind_reason=row["kind_reason"],
        posted_on=row["posted_on"],
        apply_start=row["apply_start"],
        apply_end=row["apply_end"],
        first_seen_at=row["first_seen_at"],
        is_new=effective_on is not None and effective_on >= today - timedelta(days=1),
        source_id=row["source_id"],
        org_name=row["org_name"],
        board_name=row["board_name"],
        category=row["category"],
        region=row["region"],
    )


def to_run(run: CrawlRun | Mapping[str, Any]) -> RunOut:
    data = run.model_dump() if isinstance(run, CrawlRun) else dict(run)
    started, finished = data.get("started_at"), data.get("finished_at")
    done = data.get("done_sources") or 0
    return RunOut(
        **{k: v for k, v in data.items() if k in RunOut.model_fields},
        duration_sec=(finished - started).total_seconds() if started and finished else None,
        success_rate=(data.get("ok_count") or 0) / done if done else None,
    )
