# 공고 레이더 — 자주 쓰는 명령 모음
.PHONY: install seed import crawl worker api web dev test lint build gen-api docker

CSV ?= data/SCRAP_SITES.csv

install:            ## Python/Node 의존성과 Chromium 설치
	uv sync --all-packages
	uv run playwright install chromium
	cd frontend && npm ci

seed:               ## 레포에 포함된 샘플 사이트 15개 등록
	uv run crawler seed

import:             ## 전체 사이트 목록 CSV 가져오기 (make import CSV=경로)
	uv run crawler import-csv $(CSV)

crawl:              ## 지금 바로 수집 (CLI, 진행률 표시)
	uv run crawler run

worker:             ## 대시보드의 '지금 수집' 요청을 처리하는 워커
	uv run crawler worker

api:                ## FastAPI 개발 서버 (:8000)
	uv run fastapi dev

web:                ## Vite 개발 서버 (:5173, /api는 :8000으로 프록시)
	cd frontend && npm run dev

dev:                ## API + 워커 + 웹을 한 번에 (Ctrl+C로 모두 종료)
	@trap 'kill 0' INT TERM; \
	uv run fastapi dev & uv run crawler worker & (cd frontend && npm run dev) & wait

test:               ## 전체 테스트 (Playwright 통합 테스트 포함 + 프론트엔드 유틸)
	uv run pytest
	cd frontend && npm test

lint:
	uv run ruff check . && uv run ruff format --check .
	cd frontend && npm run lint

build:              ## 프론트엔드 프로덕션 빌드 (FastAPI가 dist를 함께 서빙)
	cd frontend && npm run build

gen-api:            ## OpenAPI 스키마 → 프론트엔드 TS 타입 재생성
	cd frontend && npm run gen:api

docker:             ## 전체 스택을 컨테이너로 실행 → http://localhost:8000
	docker compose up --build
