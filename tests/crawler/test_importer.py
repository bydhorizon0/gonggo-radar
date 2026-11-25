import csv

import pytest

from crawler.sites.importer import clean_url, load_csv, normalize_selector, row_to_config
from crawler.sites.regions import match_region
from scrap_core.enums import FetchMode, SourceCategory

COLUMNS = (
    "site_cat,site_seq,site_nm_id,name,url,pub_yn,type,note,description,page_url,"
    "page_wait_sec,detail_url,list_sel,no_sel,title_sel,id_sel,id_attr,id_pattern"
).split(",")


def make_row(**kw) -> dict[str, str]:
    base = dict.fromkeys(COLUMNS, "")
    base.update(
        site_cat="기타",
        site_seq="900",
        site_nm_id="exampleTp",
        name="예시테크노파크",
        url="https://tp.example.kr/",
        pub_yn="Y",
        type="JAVA",
        note="예시테크노파크",
        page_url="https://tp.example.kr/board?page={no}",
        page_wait_sec="0",
        detail_url="https://tp.example.kr/view?seq={id}",
        list_sel="css=table > tbody > tr",
        title_sel="css=td:nth-of-type(2) > a",
        id_sel="css=td:nth-of-type(2) > a",
        id_attr="href",
        id_pattern="seq=([0-9]+)",
    )
    base.update(kw)
    return base


def test_basic_html_row():
    cfg = row_to_config(make_row())
    assert cfg.id == 900
    assert cfg.fetch_mode is FetchMode.HTML
    assert cfg.category is SourceCategory.AGENCY
    assert cfg.enabled
    assert cfg.list_selector == "css=table > tbody > tr"
    assert not cfg.is_notice_board


def test_local_gov_region_from_note_and_notice_board_detection():
    cfg = row_to_config(
        make_row(
            site_cat="지자체",
            site_nm_id="PRV_16",
            name="양천구",
            note="서울시",
            description="양천구 고시공고",
            page_url="https://gu.example.kr/seol/gosiList.do?pageIndex={no}",
        )
    )
    assert cfg.category is SourceCategory.LOCAL_GOV
    assert cfg.region == "서울"
    assert cfg.board_name == "양천구 고시공고"
    assert cfg.is_notice_board


def test_general_board_default_for_government_boards():
    gov = dict(site_cat="지자체", note="경기도", page_url="https://si.example.kr/bbs?page={no}")
    assert row_to_config(make_row(**gov, description="○○시 공지사항")).is_notice_board
    assert not row_to_config(make_row(**gov, description="○○시 기업지원 정보")).is_notice_board
    assert not row_to_config(make_row()).is_notice_board  # 테크노파크 등 유관기관


def test_bok_branch_is_agency_with_branch_region():
    cfg = row_to_config(
        make_row(site_cat="지자체", site_nm_id="bok", name="한국은행", note="한국은행-목포")
    )
    assert cfg.category is SourceCategory.AGENCY
    assert cfg.region == "전남"


@pytest.mark.parametrize(
    ("type_", "mode"),
    [("JAVA", FetchMode.HTML), ("", FetchMode.HTML), ("GET", FetchMode.API_GET),
     ("POST", FetchMode.API_POST)],
)  # fmt: skip
def test_fetch_mode_mapping(type_, mode):
    assert row_to_config(make_row(type=type_)).fetch_mode is mode


def test_api_selectors_are_kept_as_json_keys():
    cfg = row_to_config(make_row(type="GET", list_sel="/content", title_sel="title", id_sel="no"))
    assert (cfg.list_selector, cfg.title_selector, cfg.id_selector) == ("/content", "title", "no")


def test_disabled_and_category_mapping():
    assert not row_to_config(make_row(pub_yn="N")).enabled
    assert row_to_config(make_row(site_cat="중앙부처")).region == "전국"
    assert row_to_config(make_row(site_cat="기업마당")).category is SourceCategory.PORTAL


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("css=a", "css=a"),
        ("xpath=td[2]//a", "xpath=td[2]//a"),
        ("td:nth-of-type(2) a", "css=td:nth-of-type(2) a"),
        ("//*[@id='list']/tr", "xpath=//*[@id='list']/tr"),
        ("", None),
    ],
)
def test_normalize_selector(raw, expected):
    assert normalize_selector(raw, FetchMode.HTML) == expected


def test_clean_url_removes_session_and_csrf():
    url = "https://a.kr/board.do;jsessionid=889D7F?pageIndex={no}&_csrf=b5b9-0602&x=1"
    assert clean_url(url) == "https://a.kr/board.do?pageIndex={no}&x=1"
    assert clean_url("https://a.kr/l?_csrf=abc") == "https://a.kr/l"
    assert clean_url("https://a.kr/v?bbsSn={1228663}") == "https://a.kr/v?bbsSn={id}"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("경기테크노파크", "경기"),
        ("경상북도문화콘텐츠진흥원", "경북"),
        ("대구경북디자인진흥원", "대구"),
        ("춘천바이오산업진흥원", "강원"),
        ("전남광주통합특별시", "광주"),
        ("경기도 이천시청 - 기업지원소식", "경기"),
        ("중소벤처기업진흥공단", None),
    ],
)
def test_match_region(text, expected):
    assert match_region(text) == expected


def test_load_csv(tmp_path):
    path = tmp_path / "sites.csv"
    with path.open("w", encoding="utf-8", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=COLUMNS, quoting=csv.QUOTE_ALL)
        writer.writeheader()
        writer.writerow(make_row())
        writer.writerow(make_row(site_seq="901", pub_yn="N"))
        writer.writerow(make_row(site_seq="902", list_sel=""))
    report = load_csv(path)
    assert (report.enabled, report.disabled) == (1, 1)
    assert report.skipped == [("902", "목록 URL 또는 목록 셀렉터 없음")]
