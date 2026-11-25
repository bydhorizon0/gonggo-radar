from datetime import date

import pytest

from crawler.engine.extract import (
    build_detail_url,
    clean_title,
    extract_dates,
    extract_title_deadline,
    make_external_id,
    to_parsed_item,
)
from crawler.engine.parser import RawItem
from crawler.sites.models import SiteConfig
from scrap_core.enums import AnnouncementKind, SourceCategory

TODAY = date(2026, 11, 25)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("[공지] 2026년 수출바우처 모집 N", "2026년 수출바우처 모집"),
        ("  창업 패키지\n\t모집   new ", "창업 패키지 모집"),
        ("공지 새 글 스마트공장 지원", "스마트공장 지원"),
        ("R&D 과제 공고 첨부파일", "R&D 과제 공고"),
        ("N잡러 지원사업", "N잡러 지원사업"),
        ("직권조치 결과 공고새로운글", "직권조치 결과 공고"),
        ("AI 숏폼 워크숍 새로운게시글", "AI 숏폼 워크숍"),
        ("★[모집마감] 레저드론 교육", "[모집마감] 레저드론 교육"),
        ("[45415] 거주불명자 최고 공고 첨부파일 있음", "[45415] 거주불명자 최고 공고"),
        ("새로운 글로벌 시장 진출 지원사업 공고", "새로운 글로벌 시장 진출 지원사업 공고"),
        ("새 글로벌 창업 지원", "새 글로벌 창업 지원"),
        ("창업 지원 공고 새 글", "창업 지원 공고"),
    ],
)
def test_clean_title(raw, expected):
    assert clean_title(raw) == expected


@pytest.mark.parametrize(
    ("text", "posted", "start", "end"),
    [
        ("99 제목 2026-11-01", date(2026, 11, 1), None, None),
        ("제목 2026.11.01 ~ 2026.11.30 2026-11-01",
         date(2026, 11, 1), date(2026, 11, 1), date(2026, 11, 30)),
        ("제목 2026.11.10 ~ 12.05 26.11.09",
         date(2026, 11, 9), date(2026, 11, 10), date(2026, 12, 5)),
        ("제목 2026.12.20 ~ 01.10", None, date(2026, 12, 20), date(2027, 1, 10)),
        ("제목 2026년 11월 3일", date(2026, 11, 3), None, None),
        ("제목 등록 2026/11/20 마감 2026/12/31", date(2026, 11, 20), None, date(2026, 12, 31)),
        ("제목 조회 1234", None, None, None),
        ("버전 1.2.3 안내 2026-13-45", None, None, None),
    ],
)  # fmt: skip
def test_extract_dates(text, posted, start, end):
    d = extract_dates(text, today=TODAY)
    assert (d.posted_on, d.apply_start, d.apply_end) == (posted, start, end)


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("청년 창업 지원사업 모집(~12.15)", date(2026, 12, 15)),
        ("수출 상담회 참가기업 모집 (마감 12/20)", date(2026, 12, 20)),
        ("모집 공고(~2027.01.31)", date(2027, 1, 31)),
        ("연초 공고(~1.10)", date(2027, 1, 10)),
        ("일반 공지", None),
    ],
)
def test_extract_title_deadline(title, expected):
    assert extract_title_deadline(title, reference=TODAY) == expected


def test_build_detail_url_variants():
    page = "https://ex.kr/board/list.do?page=1"
    assert build_detail_url("https://ex.kr/v?id={id}", ("7",), None, page) == "https://ex.kr/v?id=7"
    assert (
        build_detail_url("https://ex.kr/v?a={id-1}&b={id-2}", ("1", "2"), None, page)
        == "https://ex.kr/v?a=1&b=2"
    )
    # 그룹이 모자라면 href → 목록 URL 순으로 대체
    assert build_detail_url("https://ex.kr/v?a={id-1}&b={id-2}", ("1",), "v2?x=1", page) == (
        "https://ex.kr/board/v2?x=1"
    )
    assert build_detail_url(None, (), "javascript:go(1)", page) == page


def test_external_id_falls_back_to_hash():
    assert make_external_id(("1", "2"), "t", "u") == "1:2"
    hashed = make_external_id((), "제목", "https://ex.kr")
    assert hashed.startswith("h:") and len(hashed) == 18
    assert hashed == make_external_id((), "제목", "https://ex.kr")


def test_to_parsed_item_end_to_end():
    cfg = SiteConfig(
        id=1, org_code="t", org_name="테스트", category=SourceCategory.AGENCY, region="전국",
        list_url="https://ex.kr/list?page={no}", detail_url="https://ex.kr/view?seq={id}",
        list_selector="css=tr",
    )  # fmt: skip
    raw = RawItem(
        title="[공지] 스마트공장 지원사업 참여기업 모집(~12.15) N",
        id_parts=("55",),
        href=None,
        row_text="1 스마트공장 지원사업 참여기업 모집 2026-11-20",
    )
    item = to_parsed_item(raw, cfg, page_url="https://ex.kr/list?page=1", today=TODAY)
    assert item.title == "스마트공장 지원사업 참여기업 모집(~12.15)"
    assert item.url == "https://ex.kr/view?seq=55"
    assert item.external_id == "55"
    assert item.posted_on == date(2026, 11, 20)
    assert item.apply_end == date(2026, 12, 15)
    assert item.kind is AnnouncementKind.SUPPORT


def test_hash_id_is_stable_across_pages_when_no_link():
    cfg = SiteConfig(
        id=1, org_code="t", org_name="t", category=SourceCategory.AGENCY, region="전국",
        list_url="https://ex.kr/list?pageNo={no}", list_selector="css=tr",
    )  # fmt: skip
    raw = RawItem(title="링크 없는 공고", id_parts=(), href=None, row_text="링크 없는 공고")
    on_p1 = to_parsed_item(raw, cfg, page_url="https://ex.kr/list?pageNo=1", today=TODAY)
    on_p2 = to_parsed_item(raw, cfg, page_url="https://ex.kr/list?pageNo=2", today=TODAY)
    assert on_p1.external_id == on_p2.external_id
