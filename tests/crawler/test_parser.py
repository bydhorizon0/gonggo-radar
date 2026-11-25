from pathlib import Path

import pytest

from crawler.engine.parser import SelectorError, parse_html_list, parse_json_list
from crawler.sites.models import SiteConfig
from scrap_core.enums import FetchMode, SourceCategory

FIXTURES = Path(__file__).parent / "fixtures"


def cfg(**kw) -> SiteConfig:
    base = dict(
        id=1,
        org_code="t",
        org_name="테스트",
        category=SourceCategory.AGENCY,
        region="전국",
        list_url="https://ex.kr/board/list.do?page={no}",
        detail_url="https://ex.kr/board/view.do?seq={id}",
        list_selector="css=table.list > tbody > tr",
        title_selector="css=td:nth-of-type(2) > a",
        id_selector="css=td:nth-of-type(2) > a",
        id_attr="href",
        id_pattern=r"seq=([0-9]+)",
    )
    return SiteConfig(**(base | kw))


def html(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def test_css_rows_titles_ids_and_row_text():
    items = parse_html_list(html("table_board.html"), cfg())
    assert [i.id_parts for i in items] == [("1201",), (), ("1150",)]
    assert items[0].href == "./view.do?seq=1201&page=1"
    assert "2026.11.01 ~ 2026.11.30" in items[0].row_text


def test_ellipsized_title_uses_title_attribute():
    items = parse_html_list(html("table_board.html"), cfg())
    assert items[1].title == "2026년 하반기 스마트공장 구축 지원사업 추가 모집 안내(연장)"


def test_onclick_pattern():
    items = parse_html_list(
        html("table_board.html"), cfg(id_pattern=r"fn_view\('([0-9]+)'", id_attr="href")
    )
    assert items[1].id_parts == ("1188",)


def test_xpath_absolute_list_and_relative_fields():
    c = cfg(
        list_selector='xpath=//*[@id="content"]/div/table/tbody/tr',
        title_selector="xpath=td[2]//a",
        id_selector="xpath=//a",  # '//'로 시작해도 행 기준으로 평가돼야 한다
    )
    items = parse_html_list(html("table_board.html"), c)
    assert len(items) == 3
    assert items[2].id_parts == ("1150",)


def test_empty_board_row_is_skipped():
    c = cfg(list_selector="css=table > tbody > tr", title_selector="css=td")
    assert parse_html_list(html("empty_board.html"), c) == []


def test_multi_group_id_pattern():
    markup = '<table class="list"><tbody><tr><td>1</td><td><a href="view.do?lawseq=12&hseq=34">제목</a></td></tr></tbody></table>'
    items = parse_html_list(markup, cfg(id_pattern=r"lawseq=([0-9]+)&hseq=([0-9]+)"))
    assert items[0].id_parts == ("12", "34")


def test_invalid_selector_raises_selector_error():
    with pytest.raises(SelectorError):
        parse_html_list(html("table_board.html"), cfg(list_selector="xpath=//*[@id=="))


def test_json_list_with_nested_path_and_multi_keys():
    payload = {
        "result": {
            "noticeList": [
                {"TITLE": "  창업 지원사업  공고 ", "NOTICE_SEQ": 77, "REG_DT": "2026-11-20",
                 "CONTENT": "x" * 100},
                {"TITLE": "", "NOTICE_SEQ": 78},
            ]
        }
    }  # fmt: skip
    c = cfg(
        fetch_mode=FetchMode.API_POST,
        list_selector="result/noticeList",
        title_selector="TITLE",
        id_selector="NOTICE_SEQ",
    )
    items = parse_json_list(payload, c)
    assert len(items) == 1
    assert items[0].title == "창업 지원사업 공고"
    assert items[0].id_parts == ("77",)
    assert "2026-11-20" in items[0].row_text
    assert "xxxx" not in items[0].row_text

    c2 = c.model_copy(update={"id_selector": "gb,no", "list_selector": "/gosis",
                              "title_selector": "title"})  # fmt: skip
    items2 = parse_json_list({"gosis": [{"title": "고시", "gb": "A", "no": 3}]}, c2)
    assert items2[0].id_parts == ("A", "3")


def test_json_bad_path_raises():
    with pytest.raises(SelectorError):
        parse_json_list({"data": {}}, cfg(fetch_mode=FetchMode.API_GET, list_selector="data"))
