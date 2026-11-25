"""목록 행(RawItem)을 저장 가능한 공고(ParsedItem)로 바꾸는 순수 함수."""

import hashlib
import re
from dataclasses import dataclass
from datetime import date, timedelta
from urllib.parse import urljoin

from crawler.engine.classify import classify
from crawler.engine.parser import RawItem, normalize_ws
from crawler.sites.models import SiteConfig
from scrap_core.enums import AnnouncementKind


@dataclass(frozen=True, slots=True)
class Dates:
    posted_on: date | None = None
    apply_start: date | None = None
    apply_end: date | None = None


@dataclass(frozen=True, slots=True)
class ParsedItem:
    external_id: str
    title: str
    url: str
    kind: AnnouncementKind
    kind_reason: str | None
    posted_on: date | None
    apply_start: date | None
    apply_end: date | None


# ---------------------------------------------------------------- 제목 정리

_LEADING_BADGE = re.compile(
    r"^(?:\[?(?:공지|NEW|new|New|N|HOT|hot|새\s?글|중요)\]?\s+|[★☆●■◆▶]\s*)+"
)
_TRAILING_BADGE = re.compile(
    r"(?:\s+(?:NEW|new|New|N|HOT|hot|새\s?글|첨부\s?파일|파일|첨부|D-\d+|마감|진행중))+$"
)
# 뒤에 한글/영숫자가 이어지면 단어의 일부('새로운 글로벌')이므로 지우지 않는다.
_INLINE_BADGE = re.compile(
    r"(?:새\s?글|새로운\s?(?:게시)?글|첨부\s?파일\s?있음)(?![가-힣A-Za-z0-9])"
)


def clean_title(title: str) -> str:
    title = normalize_ws(title)
    title = _LEADING_BADGE.sub("", title)
    title = _TRAILING_BADGE.sub("", title)
    title = _INLINE_BADGE.sub("", title)
    return normalize_ws(title)


# ---------------------------------------------------------------- 날짜

_DATE = re.compile(
    r"(?<![\d.])(?P<y>20\d{2}|\d{2})\s*[.\-/년]\s*(?P<m>\d{1,2})\s*[.\-/월]\s*(?P<d>\d{1,2})(?:\s*일)?\.?(?![\d])"
)
_RANGE_SEP = re.compile(r"^\s*(?:~|∼|〜|～|–|-|부터)\s*$")
# '2026.01.05 ~ 02.15' 처럼 끝 날짜에 연도가 빠진 경우
_SHORT_END = re.compile(
    r"^\s*(?:~|∼|〜|～|–|-)\s*(?P<m>\d{1,2})\s*[.\-/월]\s*(?P<d>\d{1,2})(?![\d])"
)
_TITLE_DEADLINE = re.compile(
    r"(?:~|∼|〜|～|마감\s*:?)\s*(?:(?P<y>20\d{2})\s*[.\-/년]\s*)?(?P<m>\d{1,2})\s*[.\-/월]\s*(?P<d>\d{1,2})(?![\d])"
)


def _mkdate(y: int, m: int, d: int) -> date | None:
    if y < 100:
        y += 2000
    try:
        return date(y, m, d)
    except ValueError:
        return None


def _roll_forward(m: int, d: int, reference: date) -> date | None:
    """연도 없는 월/일을 기준일에 가장 가까운(30일 이전까지 허용) 날짜로 해석한다."""
    candidate = _mkdate(reference.year, m, d)
    if candidate is None:
        return None
    if candidate < reference - timedelta(days=30):
        candidate = _mkdate(reference.year + 1, m, d)
    return candidate


def extract_dates(text: str, *, today: date) -> Dates:
    matches = [
        (m, dt)
        for m in _DATE.finditer(text)
        if (dt := _mkdate(int(m["y"]), int(m["m"]), int(m["d"])))
        and date(2000, 1, 1) <= dt <= today + timedelta(days=3 * 365)
    ]
    ranges: list[tuple[date, date]] = []
    singles: list[date] = []
    i = 0
    while i < len(matches):
        m, dt = matches[i]
        if i + 1 < len(matches):
            m2, dt2 = matches[i + 1]
            if _RANGE_SEP.match(text[m.end() : m2.start()]) and dt <= dt2:
                ranges.append((dt, dt2))
                i += 2
                continue
        if short := _SHORT_END.match(text[m.end() :]):
            end = _mkdate(dt.year, int(short["m"]), int(short["d"]))
            if end and end < dt:
                end = _mkdate(dt.year + 1, int(short["m"]), int(short["d"]))
            if end:
                ranges.append((dt, end))
                i += 1
                continue
        singles.append(dt)
        i += 1

    past = [d for d in singles if d <= today + timedelta(days=1)]
    future = [d for d in singles if d > today + timedelta(days=1)]
    posted_on = max(past) if past else None
    if ranges:
        apply_start, apply_end = ranges[0]
    elif future:
        apply_start, apply_end = None, min(future)
    else:
        apply_start = apply_end = None
    return Dates(posted_on, apply_start, apply_end)


def extract_title_deadline(title: str, *, reference: date) -> date | None:
    m = _TITLE_DEADLINE.search(title)
    if not m:
        return None
    if m["y"]:
        return _mkdate(int(m["y"]), int(m["m"]), int(m["d"]))
    return _roll_forward(int(m["m"]), int(m["d"]), reference)


# ---------------------------------------------------------------- URL / ID


def build_detail_url(
    template: str | None, id_parts: tuple[str, ...], href: str | None, page_url: str
) -> str:
    if template and id_parts and "{id" in template:
        url = template.replace("{id}", id_parts[0])
        for idx, part in enumerate(id_parts, start=1):
            url = url.replace(f"{{id-{idx}}}", part)
        if "{id" not in url:
            return url
    if href and not href.strip().lower().startswith(("javascript:", "#")):
        return urljoin(page_url, href.strip())
    return page_url


def make_external_id(id_parts: tuple[str, ...], title: str, url: str) -> str:
    if id_parts:
        return ":".join(id_parts)
    digest = hashlib.sha1(f"{title}|{url}".encode()).hexdigest()[:16]
    return f"h:{digest}"


def to_parsed_item(raw: RawItem, cfg: SiteConfig, *, page_url: str, today: date) -> ParsedItem:
    title = clean_title(raw.title)
    url = build_detail_url(cfg.detail_url, raw.id_parts, raw.href, page_url)
    dates = extract_dates(raw.row_text, today=today)
    apply_end = dates.apply_end or extract_title_deadline(title, reference=dates.posted_on or today)
    kind, reason = classify(title, is_notice_board=cfg.is_notice_board)
    # ID도 상세 링크도 없으면 url은 페이지 번호가 들어간 목록 URL이다. 해시에는 페이지와
    # 무관한 목록 템플릿을 써서, 같은 공고가 다른 페이지에서 보여도 같은 ID가 되게 한다.
    hash_key = cfg.list_url if url == page_url else url
    return ParsedItem(
        external_id=make_external_id(raw.id_parts, title, hash_key),
        title=title,
        url=url,
        kind=kind,
        kind_reason=reason,
        posted_on=dates.posted_on,
        apply_start=dates.apply_start,
        apply_end=apply_end,
    )
