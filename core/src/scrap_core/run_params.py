from pydantic import BaseModel, Field


class RunParams(BaseModel):
    """수집 실행 범위. 백엔드가 큐에 넣고 크롤러 워커가 읽는다."""

    category: str | None = None
    region: str | None = None
    source_ids: list[int] | None = None
    limit: int | None = Field(default=None, ge=1)
    max_pages: int | None = Field(default=None, ge=1, le=10)
