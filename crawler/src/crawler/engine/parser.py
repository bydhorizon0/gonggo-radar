"""렌더링된 HTML/JSON에서 목록 행을 뽑는 순수 함수.

브라우저 의존성이 없어서 저장된 HTML 픽스처만으로 테스트할 수 있다.
셀렉터 문법은 Playwright와 같다: `css=…`, `xpath=…`(행 기준 상대 경로 지원).
"""

import re
from dataclasses import dataclass
from typing import Any

from lxml import etree, html
from lxml.cssselect import CSSSelector
from lxml.html import HtmlElement

from crawler.sites.models import SiteConfig


class SelectorError(ValueError):
    """셀렉터 문법 오류 또는 평가 실패."""


@dataclass(frozen=True, slots=True)
class RawItem:
    title: str
    id_parts: tuple[str, ...]
    href: str | None
    row_text: str


_WS = re.compile(r"\s+")
_EMPTY_ROW = re.compile(
    r"(등록된|검색된|조회된).*(없습니다|없음)|데이터가 없습니다|결과가 없습니다"
)


def normalize_ws(text: str | None) -> str:
    return _WS.sub(" ", text or "").strip()


def _select(node: HtmlElement, selector: str, *, relative: bool) -> list[HtmlElement]:
    try:
        if selector.startswith("xpath="):
            expr = selector.removeprefix("xpath=")
            if relative and expr.startswith("/"):
                expr = "." + expr  # 행 기준으로 한정
            found = node.xpath(expr)
            return [el for el in found if isinstance(el, HtmlElement)]
        css = selector.removeprefix("css=")
        return CSSSelector(css)(node)
    except (etree.XPathError, SyntaxError, ValueError) as exc:  # cssselect 오류는 SyntaxError 계열
        raise SelectorError(f"셀렉터 오류 {selector!r}: {exc}") from exc


def _first(node: HtmlElement, selector: str | None) -> HtmlElement | None:
    if not selector:
        return None
    found = _select(node, selector, relative=True)
    return found[0] if found else None


def _attr(el: HtmlElement, row: HtmlElement, attr: str) -> str | None:
    """지정 속성을 요소 → 하위 요소 → 행 순서로 찾는다(onclick이 tr에 있는 경우 등)."""
    if (value := el.get(attr)) is not None:
        return value
    for child in el.iterdescendants():
        if isinstance(child, HtmlElement) and (value := child.get(attr)) is not None:
            return value
    return row.get(attr)


def _apply_pattern(value: str | None, pattern: str | None) -> tuple[str, ...]:
    if value is None:
        return ()
    value = value.strip()
    if not pattern:
        return (value,) if value else ()
    try:
        m = re.search(pattern, value)
    except re.error as exc:
        raise SelectorError(f"ID 정규식 오류 {pattern!r}: {exc}") from exc
    if not m:
        return ()
    groups = tuple(g for g in m.groups() if g) or (m.group(0),)
    return groups


def _title_of(el: HtmlElement) -> str:
    text = normalize_ws(el.text_content())
    # 말줄임 처리된 제목은 title 속성에 전체 제목이 있는 경우가 많다.
    full = normalize_ws(el.get("title"))
    if full and (not text or (text.endswith(("...", "…")) and len(full) > len(text))):
        return full
    return text


def _first_href(*nodes: HtmlElement | None) -> str | None:
    for node in nodes:
        if node is None:
            continue
        if node.tag == "a" and node.get("href"):
            return node.get("href")
        for a in node.iterdescendants("a"):
            if a.get("href"):
                return a.get("href")
    return None


def parse_html_list(markup: str, cfg: SiteConfig) -> list[RawItem]:
    if not markup.strip():
        return []
    doc = html.fromstring(markup)
    rows = _select(doc, cfg.list_selector, relative=False)
    items: list[RawItem] = []
    for row in rows:
        title_el = _first(row, cfg.title_selector) if cfg.title_selector else row
        if title_el is None:
            continue
        title = _title_of(title_el)
        id_el = _first(row, cfg.id_selector) if cfg.id_selector else row
        raw_id = None
        if id_el is not None:
            raw_id = _attr(id_el, row, cfg.id_attr) if cfg.id_attr else id_el.text_content()
        id_parts = _apply_pattern(raw_id, cfg.id_pattern)
        row_text = normalize_ws(row.text_content())
        if not title or (not id_parts and _EMPTY_ROW.search(row_text)):
            continue
        items.append(RawItem(title, id_parts, _first_href(id_el, title_el), row_text))
    return items


def _walk_json(payload: Any, path: str) -> Any:
    node = payload
    for key in (p for p in path.split("/") if p):
        if isinstance(node, dict):
            node = node.get(key)
        elif isinstance(node, list) and key.isdigit():
            node = node[int(key)]
        else:
            return None
    return node


def parse_json_list(payload: Any, cfg: SiteConfig) -> list[RawItem]:
    rows = _walk_json(payload, cfg.list_selector)
    if not isinstance(rows, list):
        raise SelectorError(f"JSON 경로 {cfg.list_selector!r}에서 목록을 찾지 못했습니다")
    id_keys = [k.strip() for k in (cfg.id_selector or "").split(",") if k.strip()]
    items: list[RawItem] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        title = normalize_ws(str(row.get(cfg.title_selector or "title") or ""))
        id_parts = tuple(str(row[k]) for k in id_keys if row.get(k) not in (None, ""))
        # 날짜 추출용 텍스트: 본문 같은 긴 값은 빼고 짧은 스칼라 값만 모은다.
        scalars = [str(v) for v in row.values() if isinstance(v, str | int) and len(str(v)) <= 40]
        if title:
            items.append(RawItem(title, id_parts, None, normalize_ws(" ".join(scalars))))
    return items
