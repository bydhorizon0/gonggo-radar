"""크롤러의 DB 쓰기 계층. SQLite 단일 writer 원칙에 맞춰 쓰기를 asyncio.Lock으로 직렬화한다."""

import asyncio
import json
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy import func, select, text, update
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.ext.asyncio import AsyncEngine

from crawler.engine.classify import classify
from crawler.engine.extract import ParsedItem
from crawler.sites.models import SiteConfig
from scrap_core.enums import ErrorType, ResultStatus, RunStatus, RunTrigger
from scrap_core.models import Announcement, CrawlResult, CrawlRun, Source, utcnow
from scrap_core.run_params import RunParams


@dataclass(frozen=True, slots=True)
class SourceOutcome:
    source_id: int
    status: ResultStatus
    pages_fetched: int
    items_found: int
    items_new: int
    started_at: datetime
    finished_at: datetime
    duration_ms: int
    error_type: ErrorType | None = None
    error_message: str | None = None


@dataclass(frozen=True, slots=True)
class ClaimedRun:
    id: int
    trigger: str
    params: RunParams


class Store:
    def __init__(self, engine: AsyncEngine) -> None:
        self.engine = engine
        self._lock = asyncio.Lock()

    # ------------------------------------------------------------ sources

    async def upsert_sources(self, configs: Iterable[SiteConfig]) -> int:
        rows = [c.model_dump(mode="json") for c in configs]
        if not rows:
            return 0
        now = utcnow()
        for row in rows:
            row["updated_at"] = now
        stmt = insert(Source).values(rows)
        # 대시보드에서 바꾼 enabled는 덮어쓰지 않고, 설정 컬럼만 갱신한다.
        keep = {"id", "enabled", "created_at"}
        stmt = stmt.on_conflict_do_update(
            index_elements=["id"],
            set_={c: stmt.excluded[c] for c in rows[0] if c not in keep},
        )
        async with self._lock, self.engine.begin() as conn:
            await conn.execute(stmt)
        return len(rows)

    async def count_sources(self) -> int:
        async with self.engine.connect() as conn:
            return (await conn.execute(select(func.count()).select_from(Source))).scalar_one()

    async def load_configs(self, params: RunParams | None = None) -> list[SiteConfig]:
        params = params or RunParams()
        stmt = select(Source).order_by(Source.id)
        if params.source_ids:
            stmt = stmt.where(Source.id.in_(params.source_ids))  # type: ignore[attr-defined]
        else:
            stmt = stmt.where(Source.enabled.is_(True))  # type: ignore[attr-defined]
        if params.category:
            stmt = stmt.where(Source.category == params.category)
        if params.region:
            stmt = stmt.where(Source.region == params.region)
        if params.limit:
            stmt = stmt.limit(params.limit)
        async with self.engine.connect() as conn:
            rows = (await conn.execute(stmt)).mappings().all()
        return [SiteConfig.model_validate(dict(r)) for r in rows]

    # ------------------------------------------------------------ runs

    async def enqueue_run(self, trigger: RunTrigger, params: RunParams) -> int:
        async with self._lock, self.engine.begin() as conn:
            result = await conn.execute(
                insert(CrawlRun)
                .values(
                    status=RunStatus.QUEUED,
                    trigger=trigger,
                    params=params.model_dump(exclude_none=True),
                    queued_at=utcnow(),
                )
                .returning(CrawlRun.id)
            )
            return result.scalar_one()

    async def start_run_now(self, trigger: RunTrigger, params: RunParams) -> int:
        """큐를 거치지 않고 바로 running 상태의 run을 만든다(CLI 실행용)."""
        now = utcnow()
        async with self._lock, self.engine.begin() as conn:
            result = await conn.execute(
                insert(CrawlRun)
                .values(
                    status=RunStatus.RUNNING,
                    trigger=trigger,
                    params=params.model_dump(exclude_none=True),
                    queued_at=now,
                    started_at=now,
                )
                .returning(CrawlRun.id)
            )
            return result.scalar_one()

    async def has_any_run(self) -> bool:
        async with self.engine.connect() as conn:
            return (await conn.execute(select(func.count()).select_from(CrawlRun))).scalar_one() > 0

    async def has_active_run(self) -> bool:
        stmt = select(func.count()).where(
            CrawlRun.status.in_([RunStatus.QUEUED, RunStatus.RUNNING])  # type: ignore[attr-defined]
        )
        async with self.engine.connect() as conn:
            return (await conn.execute(stmt)).scalar_one() > 0

    async def claim_next_run(self) -> ClaimedRun | None:
        """가장 오래된 queued run을 원자적으로 running으로 바꾸고 가져온다."""
        async with self._lock, self.engine.begin() as conn:
            row = (
                await conn.execute(
                    text(
                        "UPDATE crawl_run SET status = :running, started_at = :now "
                        "WHERE id = (SELECT id FROM crawl_run WHERE status = :queued "
                        "ORDER BY id LIMIT 1) RETURNING id, trigger, params"
                    ),
                    {
                        "running": RunStatus.RUNNING.value,
                        "queued": RunStatus.QUEUED.value,
                        "now": utcnow().replace(tzinfo=None).isoformat(sep=" "),
                    },
                )
            ).first()
        if row is None:
            return None
        params = row.params if isinstance(row.params, dict) else _json_loads(row.params)
        return ClaimedRun(row.id, row.trigger, RunParams.model_validate(params or {}))

    async def set_run_total(self, run_id: int, total: int) -> None:
        async with self._lock, self.engine.begin() as conn:
            await conn.execute(
                update(CrawlRun).where(CrawlRun.id == run_id).values(total_sources=total)
            )

    async def finish_run(self, run_id: int, status: RunStatus, error: str | None = None) -> None:
        async with self._lock, self.engine.begin() as conn:
            await conn.execute(
                update(CrawlRun)
                .where(CrawlRun.id == run_id)
                .values(status=status, finished_at=utcnow(), error_message=error)
            )

    async def fail_stale_runs(self) -> int:
        """워커가 죽어서 running으로 남은 run을 failed로 정리한다."""
        async with self._lock, self.engine.begin() as conn:
            result = await conn.execute(
                update(CrawlRun)
                .where(CrawlRun.status == RunStatus.RUNNING)
                .values(
                    status=RunStatus.FAILED,
                    finished_at=utcnow(),
                    error_message="워커가 종료되어 중단됨",
                )
            )
            return result.rowcount or 0

    async def get_run(self, run_id: int) -> CrawlRun:
        async with self.engine.connect() as conn:
            row = (
                (await conn.execute(select(CrawlRun).where(CrawlRun.id == run_id))).mappings().one()
            )
        return CrawlRun.model_validate(dict(row))

    # ------------------------------------------------------------ results

    async def has_successful_crawl(self, source_id: int) -> bool:
        stmt = select(func.count()).where(
            CrawlResult.source_id == source_id, CrawlResult.status == ResultStatus.OK
        )
        async with self.engine.connect() as conn:
            return (await conn.execute(stmt)).scalar_one() > 0

    async def upsert_announcements(
        self,
        source_id: int,
        run_id: int,
        items: Sequence[ParsedItem],
        *,
        discovered_on: date | None = None,
    ) -> int:
        """공고를 upsert하고 새로 추가된 건수를 돌려준다.

        discovered_on은 새로 들어가는 행에만 기록된다(기준선 수집이면 None).
        """
        unique = {item.external_id: item for item in items}
        if not unique:
            return 0
        now = utcnow()
        rows = [
            {
                "source_id": source_id,
                "external_id": item.external_id,
                "title": item.title,
                "url": item.url,
                "kind": item.kind.value,
                "kind_reason": item.kind_reason,
                "posted_on": item.posted_on,
                "apply_start": item.apply_start,
                "apply_end": item.apply_end,
                "discovered_on": discovered_on,
                "first_seen_at": now,
                "last_seen_at": now,
                "first_run_id": run_id,
            }
            for item in unique.values()
        ]
        stmt = insert(Announcement).values(rows)
        ex = stmt.excluded
        stmt = stmt.on_conflict_do_update(
            index_elements=["source_id", "external_id"],
            set_={
                "title": ex.title,
                "url": ex.url,
                "kind": ex.kind,
                "kind_reason": ex.kind_reason,
                "posted_on": func.coalesce(ex.posted_on, Announcement.posted_on),
                "apply_start": func.coalesce(ex.apply_start, Announcement.apply_start),
                "apply_end": func.coalesce(ex.apply_end, Announcement.apply_end),
                "last_seen_at": ex.last_seen_at,
            },
        )
        existing_stmt = select(Announcement.external_id).where(
            Announcement.source_id == source_id,
            Announcement.external_id.in_(list(unique)),  # type: ignore[attr-defined]
        )
        async with self._lock, self.engine.begin() as conn:
            existing = set((await conn.execute(existing_stmt)).scalars())
            await conn.execute(stmt)
        return len(unique) - len(existing)

    async def record_result(self, run_id: int, outcome: SourceOutcome) -> None:
        async with self._lock, self.engine.begin() as conn:
            await conn.execute(
                insert(CrawlResult).values(
                    run_id=run_id,
                    source_id=outcome.source_id,
                    status=outcome.status,
                    error_type=outcome.error_type,
                    error_message=outcome.error_message,
                    pages_fetched=outcome.pages_fetched,
                    items_found=outcome.items_found,
                    items_new=outcome.items_new,
                    duration_ms=outcome.duration_ms,
                    started_at=outcome.started_at,
                    finished_at=outcome.finished_at,
                )
            )
            await conn.execute(
                update(CrawlRun)
                .where(CrawlRun.id == run_id)
                .values(
                    done_sources=CrawlRun.done_sources + 1,
                    ok_count=CrawlRun.ok_count + int(outcome.status is ResultStatus.OK),
                    empty_count=CrawlRun.empty_count + int(outcome.status is ResultStatus.EMPTY),
                    error_count=CrawlRun.error_count + int(outcome.status is ResultStatus.ERROR),
                    new_items=CrawlRun.new_items + outcome.items_new,
                )
            )

    # ------------------------------------------------------------ maintenance

    async def reclassify(self) -> int:
        """현재 규칙으로 저장된 공고 전체를 다시 분류한다. 바뀐 건수를 돌려준다."""
        stmt = select(
            Announcement.id,
            Announcement.title,
            Announcement.kind,
            Announcement.kind_reason,
            Source.is_notice_board,
        ).join(Source, Source.id == Announcement.source_id)
        async with self.engine.connect() as conn:
            rows = (await conn.execute(stmt)).all()
        changes = []
        for row in rows:
            kind, reason = classify(row.title, is_notice_board=row.is_notice_board)
            if (kind.value, reason) != (row.kind, row.kind_reason):
                changes.append({"_id": row.id, "kind": kind.value, "kind_reason": reason})
        if changes:
            async with self._lock, self.engine.begin() as conn:
                await conn.execute(
                    text("UPDATE announcement SET kind = :kind, kind_reason = :kind_reason "
                         "WHERE id = :_id"),
                    changes,
                )  # fmt: skip
        return len(changes)


def _json_loads(value: str | None) -> dict:
    return json.loads(value) if value else {}
