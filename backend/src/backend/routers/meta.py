from fastapi import APIRouter
from sqlalchemy import func, select

from backend.deps import SessionDep
from backend.schemas import BreakdownItem, FilterOptions
from scrap_core.models import Announcement, Source

router = APIRouter(prefix="/meta", tags=["meta"])

SIDO_ORDER = [
    "서울", "부산", "대구", "인천", "광주", "대전", "울산", "세종", "경기", "강원",
    "충북", "충남", "전북", "전남", "경북", "경남", "제주", "전국",
]  # fmt: skip
CATEGORY_ORDER = ["지자체", "중앙부처", "유관기관", "통합포털"]


@router.get("/filters")
async def filter_options(session: SessionDep) -> FilterOptions:
    """필터 선택지와 (수집 대상인) 게시판 수."""
    cat_rows = dict(
        (
            await session.exec(
                select(Source.category, func.count())
                .where(Source.enabled.is_(True))  # type: ignore[attr-defined]
                .group_by(Source.category)
            )
        ).all()
    )
    region_rows = dict(
        (
            await session.exec(
                select(Source.region, func.count())
                .where(Source.enabled.is_(True))  # type: ignore[attr-defined]
                .group_by(Source.region)
            )
        ).all()
    )
    kind_rows = dict(
        (
            await session.exec(select(Announcement.kind, func.count()).group_by(Announcement.kind))
        ).all()
    )
    return FilterOptions(
        categories=[
            BreakdownItem(key=c, count=cat_rows[c]) for c in CATEGORY_ORDER if c in cat_rows
        ],
        regions=[
            BreakdownItem(key=r, count=region_rows[r]) for r in SIDO_ORDER if r in region_rows
        ],
        kinds=[BreakdownItem(key=k, count=n) for k, n in sorted(kind_rows.items())],
    )
