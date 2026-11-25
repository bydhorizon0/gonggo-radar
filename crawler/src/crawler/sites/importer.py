"""레거시 사이트 테이블 덤프(CSV)를 정규화된 `SiteConfig`로 변환한다.

원본 컬럼: site_cat, site_seq, site_nm_id, name, url, pub_yn, type, note, description,
page_url, page_wait_sec, detail_url, list_sel, no_sel, title_sel, id_sel, id_attr, id_pattern
"""

import csv
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from crawler.sites.models import SiteConfig
from crawler.sites.regions import resolve_region
from scrap_core.enums import FetchMode, SourceCategory

_CATEGORY_MAP = {
    "지자체": SourceCategory.LOCAL_GOV,
    "중앙부처": SourceCategory.CENTRAL_GOV,
    "기업마당": SourceCategory.PORTAL,
    "창업넷": SourceCategory.PORTAL,
}
# 원본 분류가 실제 성격과 다른 기관 보정 (한국은행 지점이 '지자체'로 분류돼 있음)
_CATEGORY_OVERRIDES = {"bok": SourceCategory.AGENCY}

_FETCH_MODE_MAP = {"GET": FetchMode.API_GET, "POST": FetchMode.API_POST}

# 고시/공고형(지원사업 전용이 아닌) 게시판을 나타내는 URL 패턴
NOTICE_BOARD_URL = re.compile(r"gosi|eminwon|ofraction|saeol|ancmt|notice/list\.ulsan", re.I)

_BOARD_LABEL = re.compile(r"공지|고시|공고|소식|뉴스|지원|사업|알림|게시판|행사|자금|정보")
_JSESSIONID = re.compile(r";jsessionid=[^?#&]*", re.I)
_CSRF_PARAM = re.compile(r"([?&])_csrf=[^&#]*&?")
_LITERAL_ID = re.compile(r"\{\d+\}")


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


def clean_url(url: str | None) -> str | None:
    """오래된 세션 ID와 CSRF 토큰을 URL에서 제거한다."""
    if not url:
        return None
    url = _JSESSIONID.sub("", url)
    url = _CSRF_PARAM.sub(lambda m: m.group(1), url)
    url = url.replace("?&", "?").rstrip("&?")
    # 원본 데이터의 오타: '{1228663}'처럼 숫자가 들어간 자리표시자는 {id}로 본다.
    return _LITERAL_ID.sub("{id}", url)


def normalize_selector(selector: str | None, fetch_mode: FetchMode) -> str | None:
    """HTML 모드에서 접두사가 없는 셀렉터는 CSS로 간주해 `css=`를 붙인다."""
    selector = _clean(selector)
    if selector is None or fetch_mode is not FetchMode.HTML:
        return selector
    if selector.startswith(("css=", "xpath=")):
        return selector
    if selector.startswith(("//", "(//", "./")):
        return f"xpath={selector}"
    return f"css={selector}"


_SUPPORT_BOARD = re.compile(r"지원|기업|창업|경제|사업공고|산업")


def is_general_board(category: SourceCategory, list_url: str, board_name: str | None) -> bool:
    """지원사업 전용이 아닌 일반 공지/고시형 게시판인지 판단한다.

    분류 키워드가 없는 공고의 기본값을 정할 때 쓴다(classify.py).
    - URL이 고시공고 시스템(새올, eminwon 등)이거나 게시판명에 '고시'가 있으면 일반 게시판.
    - 지자체·중앙부처 게시판은 게시판명에 지원/기업/창업 등이 없으면 일반 공지사항으로 본다.
    """
    if NOTICE_BOARD_URL.search(list_url) or (board_name and "고시" in board_name):
        return True
    if category in (SourceCategory.LOCAL_GOV, SourceCategory.CENTRAL_GOV):
        return not (board_name and _SUPPORT_BOARD.search(board_name))
    return False


def _board_name(org_name: str, candidates: Iterable[str | None]) -> str | None:
    for raw in candidates:
        text = _clean(raw)
        if not text or text == org_name or text.startswith(("[", "(")) or len(text) > 40:
            continue
        if _BOARD_LABEL.search(text):
            return text
    return None


def row_to_config(row: Mapping[str, str]) -> SiteConfig:
    raw_cat = (row.get("site_cat") or "").strip()
    org_code = row["site_nm_id"].strip()
    org_name = row["name"].strip()
    fetch_mode = _FETCH_MODE_MAP.get((row.get("type") or "").strip().upper(), FetchMode.HTML)
    category = _CATEGORY_OVERRIDES.get(org_code) or _CATEGORY_MAP.get(
        raw_cat, SourceCategory.AGENCY
    )
    note, description = _clean(row.get("note")), _clean(row.get("description"))
    list_url = clean_url(row.get("page_url")) or clean_url(row.get("url")) or ""
    board_name = _board_name(org_name, [description, note])

    return SiteConfig(
        id=int(row["site_seq"]),
        org_code=org_code,
        org_name=org_name,
        board_name=board_name,
        category=category,
        region=resolve_region(
            category=category, org_code=org_code, texts=[note, description, org_name]
        ),
        home_url=clean_url(row.get("url")),
        list_url=list_url,
        detail_url=clean_url(row.get("detail_url")),
        fetch_mode=fetch_mode,
        list_selector=normalize_selector(row.get("list_sel"), fetch_mode) or "",
        title_selector=normalize_selector(row.get("title_sel"), fetch_mode),
        id_selector=normalize_selector(row.get("id_sel"), fetch_mode),
        id_attr=_clean(row.get("id_attr")),
        id_pattern=_clean(row.get("id_pattern")),
        wait_sec=float(_clean(row.get("page_wait_sec")) or 0),
        is_notice_board=is_general_board(category, list_url, board_name),
        enabled=(row.get("pub_yn") or "").strip().upper() == "Y",
        note=description,
    )


@dataclass
class ImportReport:
    configs: list[SiteConfig] = field(default_factory=list)
    skipped: list[tuple[str, str]] = field(default_factory=list)

    @property
    def enabled(self) -> int:
        return sum(c.enabled for c in self.configs)

    @property
    def disabled(self) -> int:
        return len(self.configs) - self.enabled


def load_csv(path: str | Path) -> ImportReport:
    report = ImportReport()
    with open(path, encoding="utf-8-sig", newline="") as fp:
        for row in csv.DictReader(fp):
            try:
                cfg = row_to_config(row)
            except (KeyError, ValueError) as exc:
                report.skipped.append((row.get("site_seq", "?"), str(exc)))
                continue
            if not cfg.list_url or not cfg.list_selector:
                report.skipped.append((str(cfg.id), "목록 URL 또는 목록 셀렉터 없음"))
                continue
            report.configs.append(cfg)
    return report
