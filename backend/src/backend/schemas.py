"""API 응답/요청 스키마."""

from datetime import date, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel

from scrap_core.enums import AnnouncementKind, ErrorType, ResultStatus, RunStatus


class KindFilter(StrEnum):
    SUPPORT = "support"
    GENERAL = "general"
    ALL = "all"


class SourceHealth(StrEnum):
    OK = "ok"
    EMPTY = "empty"
    ERROR = "error"
    UNKNOWN = "unknown"  # 아직 수집 이력 없음
    DISABLED = "disabled"


class ApplyStatus(StrEnum):
    OPEN = "open"
    CLOSED = "closed"
    UNKNOWN = "unknown"


# ---------------------------------------------------------------- announcements


class AnnouncementOut(BaseModel):
    id: int
    title: str
    url: str
    kind: AnnouncementKind
    kind_reason: str | None
    posted_on: date | None
    apply_start: date | None
    apply_end: date | None
    first_seen_at: datetime
    is_new: bool
    source_id: int
    org_name: str
    board_name: str | None
    category: str
    region: str


class AnnouncementPage(BaseModel):
    items: list[AnnouncementOut]
    total: int
    page: int
    size: int


# ---------------------------------------------------------------- stats


class RunOut(BaseModel):
    id: int
    status: RunStatus
    trigger: str
    params: dict[str, Any]
    queued_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    total_sources: int
    done_sources: int
    ok_count: int
    empty_count: int
    error_count: int
    new_items: int
    error_message: str | None
    duration_sec: float | None
    success_rate: float | None


class Overview(BaseModel):
    total: int
    new_today: int
    new_7d: int
    open_now: int
    support_ratio: float | None
    sources_enabled: int
    sources_total: int
    sources_ok: int  # 활성 게시판 중 가장 최근 수집 결과가 '정상'인 수
    last_run: RunOut | None
    last_crawled_at: datetime | None


class TimelinePoint(BaseModel):
    date: date
    count: int


class BreakdownItem(BaseModel):
    key: str
    count: int


# ---------------------------------------------------------------- sources


class SourceOut(BaseModel):
    id: int
    org_code: str
    org_name: str
    board_name: str | None
    category: str
    region: str
    home_url: str | None
    list_url: str
    fetch_mode: str
    is_notice_board: bool
    enabled: bool
    health: SourceHealth
    last_status: ResultStatus | None
    last_error_type: ErrorType | None
    last_error_message: str | None
    last_crawled_at: datetime | None
    last_success_at: datetime | None
    last_items_found: int | None
    success_rate: float | None
    history: list[ResultStatus]
    announcement_count: int


class SourceList(BaseModel):
    items: list[SourceOut]
    summary: dict[SourceHealth, int]


class CrawlResultOut(BaseModel):
    id: int
    run_id: int
    source_id: int
    org_name: str
    board_name: str | None
    status: ResultStatus
    error_type: ErrorType | None
    error_message: str | None
    pages_fetched: int
    items_found: int
    items_new: int
    duration_ms: int
    finished_at: datetime


class SourceDetail(SourceOut):
    note: str | None
    detail_url: str | None
    list_selector: str
    title_selector: str | None
    id_selector: str | None
    id_attr: str | None
    id_pattern: str | None
    recent_results: list[CrawlResultOut]
    recent_announcements: list[AnnouncementOut]


class SourcePatch(BaseModel):
    enabled: bool


# ---------------------------------------------------------------- runs


class RunDetail(RunOut):
    error_types: list[BreakdownItem]


class FilterOptions(BaseModel):
    categories: list[BreakdownItem]
    regions: list[BreakdownItem]
    kinds: list[BreakdownItem]
