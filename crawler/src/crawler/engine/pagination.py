"""목록 URL 템플릿의 페이지 자리표시자를 치환한다.

- `{no}`     : 1부터 시작하는 페이지 번호
- `{no-1}`   : 0부터 시작 (`offset={no-1}0`처럼 뒤에 0을 붙여 10단위 오프셋으로도 쓰인다)
- `{no0}`    : 0부터 시작
- `{offset}` : (페이지-1) * page_size
"""

import re

_PLACEHOLDER = re.compile(r"\{(no|no-1|no0|offset)\}")


def is_paginated(template: str) -> bool:
    return bool(_PLACEHOLDER.search(template))


def render_page_url(template: str, page: int, *, page_size: int = 10) -> str:
    if page < 1:
        raise ValueError("page는 1 이상이어야 합니다")

    def repl(m: re.Match[str]) -> str:
        match m.group(1):
            case "no":
                return str(page)
            case "no-1" | "no0":
                return str(page - 1)
            case "offset":
                return str((page - 1) * page_size)
        raise AssertionError(m.group(1))

    return _PLACEHOLDER.sub(repl, template)
