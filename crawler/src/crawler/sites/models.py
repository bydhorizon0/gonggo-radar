from pydantic import BaseModel, ConfigDict

from scrap_core.enums import FetchMode, SourceCategory
from scrap_core.models import Source


class SiteConfig(BaseModel):
    """정규화된 게시판 수집 설정. `source` 테이블 한 행과 1:1로 대응한다."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    org_code: str
    org_name: str
    board_name: str | None = None
    category: SourceCategory
    region: str
    home_url: str | None = None
    list_url: str
    detail_url: str | None = None
    fetch_mode: FetchMode = FetchMode.HTML
    list_selector: str
    title_selector: str | None = None
    id_selector: str | None = None
    id_attr: str | None = None
    id_pattern: str | None = None
    wait_sec: float = 0
    is_notice_board: bool = False
    enabled: bool = True
    note: str | None = None

    @property
    def display_name(self) -> str:
        return f"{self.org_name} · {self.board_name}" if self.board_name else self.org_name

    def to_source(self) -> Source:
        return Source(**self.model_dump(mode="json"))

    @classmethod
    def from_source(cls, source: Source) -> SiteConfig:
        return cls.model_validate(source)
