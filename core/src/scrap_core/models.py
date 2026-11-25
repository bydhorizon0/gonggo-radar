"""SQLModel 테이블 정의.

시각은 모두 UTC로 저장한다(`UTCDateTime`). 날짜 집계가 필요한 쿼리는 KST 기준으로
`date(col, '+9 hours')`를 사용한다(`scrap_core.db.KST_OFFSET`).
"""

from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import JSON, Column, DateTime, Index, TypeDecorator, UniqueConstraint
from sqlmodel import Field, SQLModel

from scrap_core.enums import AnnouncementKind, FetchMode, RunStatus, RunTrigger


def utcnow() -> datetime:
    return datetime.now(UTC)


class UTCDateTime(TypeDecorator[datetime]):
    """SQLite에는 naive UTC로 저장하고, 읽을 때는 tz-aware(UTC)로 돌려준다."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Any) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=UTC)
        return value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(self, value: datetime | None, dialect: Any) -> datetime | None:
        if value is None:
            return None
        return value.replace(tzinfo=UTC)


class Source(SQLModel, table=True):
    """수집 대상 게시판 하나. id는 원본 테이블의 site_seq를 그대로 쓴다."""

    __tablename__ = "source"

    id: int = Field(primary_key=True)
    org_code: str = Field(index=True)
    org_name: str
    board_name: str | None = None
    category: str = Field(index=True)
    region: str = Field(index=True)
    home_url: str | None = None
    list_url: str
    detail_url: str | None = None
    fetch_mode: str = Field(default=FetchMode.HTML)
    list_selector: str
    title_selector: str | None = None
    id_selector: str | None = None
    id_attr: str | None = None
    id_pattern: str | None = None
    wait_sec: float = 0
    is_notice_board: bool = False
    enabled: bool = True
    note: str | None = None
    created_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime)
    updated_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime)


class CrawlRun(SQLModel, table=True):
    __tablename__ = "crawl_run"

    id: int | None = Field(default=None, primary_key=True)
    status: str = Field(default=RunStatus.QUEUED, index=True)
    trigger: str = Field(default=RunTrigger.MANUAL)
    params: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON, nullable=False))
    queued_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime)
    started_at: datetime | None = Field(default=None, sa_type=UTCDateTime)
    finished_at: datetime | None = Field(default=None, sa_type=UTCDateTime)
    total_sources: int = 0
    done_sources: int = 0
    ok_count: int = 0
    empty_count: int = 0
    error_count: int = 0
    new_items: int = 0
    error_message: str | None = None


class CrawlResult(SQLModel, table=True):
    __tablename__ = "crawl_result"
    __table_args__ = (Index("ix_crawl_result_source_finished", "source_id", "finished_at"),)

    id: int | None = Field(default=None, primary_key=True)
    run_id: int = Field(foreign_key="crawl_run.id", index=True)
    source_id: int = Field(foreign_key="source.id")
    status: str
    error_type: str | None = None
    error_message: str | None = None
    pages_fetched: int = 0
    items_found: int = 0
    items_new: int = 0
    duration_ms: int = 0
    started_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime)
    finished_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime)


class Announcement(SQLModel, table=True):
    __tablename__ = "announcement"
    __table_args__ = (
        UniqueConstraint("source_id", "external_id", name="uq_announcement_source_external"),
        Index("ix_announcement_source_posted", "source_id", "posted_on"),
        Index("ix_announcement_kind_posted", "kind", "posted_on"),
    )

    id: int | None = Field(default=None, primary_key=True)
    source_id: int = Field(foreign_key="source.id")
    external_id: str
    title: str
    url: str
    kind: str = Field(default=AnnouncementKind.SUPPORT)
    kind_reason: str | None = None
    posted_on: date | None = Field(default=None, index=True)
    apply_start: date | None = None
    apply_end: date | None = Field(default=None, index=True)
    # 게시판의 첫 수집(기준선) 이후 증분 수집에서 새로 발견된 날(KST). 기준선 공고는 NULL.
    # 목록에 게시일이 없는 공고의 게시일 추정치로 쓴다.
    discovered_on: date | None = None
    first_seen_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime, index=True)
    last_seen_at: datetime = Field(default_factory=utcnow, sa_type=UTCDateTime)
    first_run_id: int | None = Field(default=None, foreign_key="crawl_run.id")
