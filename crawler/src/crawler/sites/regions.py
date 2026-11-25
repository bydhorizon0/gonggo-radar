"""기관명/비고 텍스트에서 17개 시도 약칭을 추론한다."""

import re

NATIONWIDE = "전국"

SIDO = (
    "서울", "부산", "대구", "인천", "광주", "대전", "울산", "세종",
    "경기", "강원", "충북", "충남", "전북", "전남", "경북", "경남", "제주",
)  # fmt: skip

_FULL_NAMES = {
    "전남광주통합특별시": "광주",
    "서울특별시": "서울", "서울시": "서울",
    "부산광역시": "부산", "부산시": "부산",
    "대구광역시": "대구", "대구시": "대구",
    "인천광역시": "인천", "인천시": "인천",
    "광주광역시": "광주", "광주시": "광주",
    "대전광역시": "대전", "대전시": "대전",
    "울산광역시": "울산", "울산시": "울산",
    "세종특별자치시": "세종", "세종시": "세종",
    "경기도": "경기",
    "강원특별자치도": "강원", "강원도": "강원",
    "충청북도": "충북", "충청남도": "충남",
    "전북특별자치도": "전북", "전라북도": "전북", "전라남도": "전남",
    "경상북도": "경북", "경상남도": "경남",
    "제주특별자치도": "제주", "제주도": "제주",
}  # fmt: skip

# 시도명이 드러나지 않는 기관/지점명에 쓰이는 주요 시군구
_CITY_TO_SIDO = {
    "강남": "서울", "빛가람": "전남", "환동해": "경북",
    "목포": "전남", "여수": "전남", "순천": "전남", "광양": "전남", "나주": "전남",
    "강릉": "강원", "춘천": "강원", "원주": "강원", "영월": "강원",
    "포항": "경북", "구미": "경북", "경주": "경북", "안동": "경북", "경산": "경북",
    "영천": "경북", "김천": "경북",
    "창원": "경남", "김해": "경남", "진주": "경남",
    "전주": "전북", "군산": "전북", "익산": "전북",
    "천안": "충남", "아산": "충남", "당진": "충남",
    "청주": "충북", "충주": "충북",
    "성남": "경기", "부천": "경기", "안양": "경기", "시흥": "경기", "용인": "경기",
    "고양": "경기", "수원": "경기", "안산": "경기", "화성": "경기", "평택": "경기",
    "오산": "경기", "의왕": "경기", "군포": "경기", "광명": "경기", "이천": "경기",
    "안성": "경기",
}  # fmt: skip


def _earliest_match(text: str, table: dict[str, str]) -> str | None:
    # 긴 키를 먼저 시도해 '광주시' 안의 '광주' 같은 부분 일치보다 전체 이름이 우선하게 한다.
    best: tuple[int, int, str] | None = None
    for key in sorted(table, key=len, reverse=True):
        pos = text.find(key)
        if pos >= 0 and (best is None or (pos, -len(key)) < (best[0], best[1])):
            best = (pos, -len(key), table[key])
    return best[2] if best else None


def match_region(text: str | None) -> str | None:
    """텍스트에서 시도를 찾는다. 정식 명칭 → 약칭 → 주요 도시 순으로 본다."""
    if not text:
        return None
    text = re.sub(r"\s+", "", text)
    for table in (_FULL_NAMES, {s: s for s in SIDO}, _CITY_TO_SIDO):
        if found := _earliest_match(text, table):
            return found
    return None


def resolve_region(*, category: str, org_code: str, texts: list[str | None]) -> str:
    """중앙부처/통합포털은 전국. 그 외에는 texts를 순서대로 보며 처음 찾은 시도를 쓴다."""
    if category in ("중앙부처", "통합포털"):
        return NATIONWIDE
    if org_code == "bok":
        # 한국은행: '한국은행-강남'처럼 지점명이 뒤에 붙는다. 본점은 전국.
        for text in texts:
            if text and "-" in text and (found := match_region(text.split("-", 1)[1])):
                return found
            m = re.search(r"\(([^)]+)\)", text or "")
            if m and (found := match_region(m.group(1))):
                return found
        return NATIONWIDE
    for text in texts:
        if found := match_region(text):
            return found
    return NATIONWIDE
