"""제목 키워드 규칙으로 공고를 지원사업(support)/일반공고(general)로 분류한다."""

from crawler.engine import classify_rules as rules
from scrap_core.enums import AnnouncementKind

_ORDERED_RULES: tuple[tuple[tuple[str, ...], AnnouncementKind], ...] = (
    (rules.STRONG_GENERAL, AnnouncementKind.GENERAL),
    (rules.STRONG_SUPPORT, AnnouncementKind.SUPPORT),
    (rules.GENERAL, AnnouncementKind.GENERAL),
    (rules.SUPPORT, AnnouncementKind.SUPPORT),
)


def classify(title: str, *, is_notice_board: bool) -> tuple[AnnouncementKind, str | None]:
    """(분류, 근거 키워드)를 돌려준다. 키워드가 없으면 게시판 성격으로 기본값을 정한다."""
    for keywords, kind in _ORDERED_RULES:
        for keyword in keywords:
            if keyword in title:
                return kind, keyword
    if is_notice_board:
        return AnnouncementKind.GENERAL, None
    return AnnouncementKind.SUPPORT, None
