import pytest

from crawler.engine.pagination import is_paginated, render_page_url


@pytest.mark.parametrize(
    ("template", "page", "expected"),
    [
        ("https://a.kr/list?page={no}", 1, "https://a.kr/list?page=1"),
        ("https://a.kr/list?page={no}", 3, "https://a.kr/list?page=3"),
        ("https://a.kr/list?page={no0}&size=20", 1, "https://a.kr/list?page=0&size=20"),
        ("https://a.kr/list?start={no-1}", 2, "https://a.kr/list?start=1"),
        ("https://a.kr/list?offset={no-1}0", 3, "https://a.kr/list?offset=20"),
        ("https://a.kr/list?pagerOffset={offset}", 3, "https://a.kr/list?pagerOffset=20"),
        ("https://a.kr/list", 1, "https://a.kr/list"),
    ],
)
def test_render_page_url(template, page, expected):
    assert render_page_url(template, page) == expected


def test_is_paginated():
    assert is_paginated("https://a.kr/?p={no}")
    assert not is_paginated("https://a.kr/view?id={id}")


def test_page_must_be_positive():
    with pytest.raises(ValueError):
        render_page_url("https://a.kr/?p={no}", 0)
