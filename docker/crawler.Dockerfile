# syntax=docker/dockerfile:1
# 크롤러 워커: SQLite 작업 큐를 폴링하며 Playwright(Chromium)로 수집한다.

FROM python:3.14-slim
COPY --from=ghcr.io/astral-sh/uv:0.12.21 /uv /uvx /bin/
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PATH=/app/.venv/bin:$PATH \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright \
    DATABASE_PATH=/data/scrap.db
WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY core core
COPY crawler crawler
COPY backend backend
# Playwright 드라이버(Node)가 slim 이미지에 없는 libatomic1을 필요로 한다.
RUN apt-get update && apt-get install -y --no-install-recommends libatomic1 \
    && uv sync --frozen --no-dev --package crawler \
    && playwright install --with-deps chromium \
    && rm -rf /var/lib/apt/lists/*
# 1) 빈 DB면 사이트 설정을 채우고(마운트된 CSV 또는 레포 샘플) 첫 수집을 큐에 넣는다.
# 2) 워커가 큐를 처리한다.
CMD ["sh", "-c", "crawler bootstrap --csv /private/SCRAP_SITES.csv && exec crawler worker"]
