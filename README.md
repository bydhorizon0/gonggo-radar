# 공고 레이더 · Gonggo Radar

공공기관(중앙부처·지자체·테크노파크·진흥원 등) 게시판의 **지원사업 공고를 비동기로 수집**하고,
수집된 공고와 **크롤러 운영 상태**를 한눈에 보여주는 대시보드입니다.

- **크롤러**: Python 3.14 · Playwright(async) · lxml — 설정 기반 범용 엔진 하나로 수백 개 게시판을 동시에 수집
- **API**: FastAPI · SQLModel · SQLite(WAL, FTS5 trigram) · Server-Sent Events
- **대시보드**: React 19 · TypeScript · Vite · TanStack Query · Tailwind CSS v4 · Recharts

![개요](docs/images/overview.png)

| 공고 탐색 | 사이트 상태 |
| --- | --- |
| ![공고 탐색](docs/images/announcements.png) | ![사이트 상태](docs/images/sources.png) |
| **실시간 수집 진행 (SSE)** | **실행 상세** |
| ![실시간 수집](docs/images/run-live.png) | ![실행 상세](docs/images/run-detail.png) |

> 스크린샷과 아래 수치는 레포에 포함된 **샘플 사이트 15개**로 만든 것입니다. (샘플 15개 기준: 3페이지 수집 27초, 성공 15/15)
> 같은 엔진으로 400여 개 기관 게시판 규모에서도 동작을 확인했습니다.

---

## 주요 기능

| 화면 | 내용 |
| --- | --- |
| **개요** | 오늘/7일 게시 공고, 접수 중 공고, 정상 수집 사이트 비율 KPI · 일별 게시 추이 · 지역별/기관 분류별 분포 · 마감 임박 공고 · 최근 수집 요약 |
| **공고 탐색** | 제목 전문 검색(FTS5 trigram, 한글 부분 일치) · 분류/지역/접수 상태 필터 · 최신순/마감 임박순 · URL에 필터 상태 보존 |
| **사이트 상태** | 게시판별 최근 상태(정상/0건/오류) · 최근 10회 결과 히스토리 · 성공률 · 오류 메시지와 셀렉터 설정 확인 · 수집 대상 on/off |
| **수집 실행** | 대시보드에서 범위(분류/지역/페이지 수)를 골라 수집 요청 → 워커가 실행 → **SSE로 사이트별 결과 실시간 표시** · 소요 시간 분포 · 오류 유형 |

- 전역 **"지원사업만 / 전체 / 일반공고"** 토글: 고시·공시송달·입찰 같은 일반 공고를 규칙 기반으로 분류해 걸러냅니다.
- 라이트/다크 테마, 모바일 레이아웃, 모든 차트에 **표 보기** 제공.

## 아키텍처

```mermaid
flowchart LR
    subgraph Crawler["crawler (Python · Playwright async)"]
        W[worker<br/>큐 폴링 · 주기 실행] --> R[CrawlRunner<br/>TaskGroup + 세마포어]
        R -->|HTML| B[Chromium<br/>소스별 BrowserContext]
        R -->|JSON API| Q[APIRequestContext]
        B --> P[parser<br/>lxml · css/xpath]
        Q --> P
        P --> X[extract · classify<br/>ID/URL/날짜/분류]
    end
    X -->|upsert| DB[(SQLite · WAL<br/>FTS5 trigram)]
    API["backend (FastAPI)"] -->|조회 · 집계| DB
    API -->|POST /api/runs<br/>queued run 등록| DB
    DB -->|claim| W
    UI["frontend (React)"] -->|REST| API
    API -->|SSE /runs/:id/events| UI
```

- **SQLite 작업 큐**: 대시보드는 `crawl_run(status='queued')` 행만 넣고, 워커가 `UPDATE … RETURNING`으로 원자적으로 가져갑니다.
  API와 크롤러가 서로를 직접 호출하지 않아서, 컨테이너가 분리돼도 동작하고 브라우저가 죽어도 API는 살아 있습니다.
- **진행률 스트리밍**: 크롤러는 사이트 하나가 끝날 때마다 결과를 기록하고, API는 이를 폴링해 `progress / result / done` 이벤트로 흘려보냅니다.

## 설계 포인트

### 1. 설정 기반 범용 크롤링 엔진
레거시 사이트 테이블 덤프(CSV)를 `SiteConfig`(Pydantic)로 **정규화**해 사용합니다. 사이트마다 코드를 쓰지 않고, 설정만으로 다음을 처리합니다.

- 셀렉터: `css=…`, `xpath=…`, 접두사 없는 CSS. 행 기준 상대 XPath(`//a` → `.//a`)도 지원합니다.
- 페이지 변수: `{no}`, `{no-1}`, `{no0}`(0부터), `{offset}`. 페이지 변수가 없는 URL은 단일 페이지로 처리합니다.
- ID 추출: `href`/`onclick`/`data-*` 속성 + 정규식. 그룹이 여럿이면 상세 URL의 `{id-1}`, `{id-2}`에 매핑합니다.
- 수집 방식: JS 렌더링 사이트(Vue 등)는 목록 셀렉터를 기다립니다. **iframe 안의 목록**은 fallback으로 찾고, **JSON API(GET/POST)** 사이트도 같은 엔진으로 수집합니다.
- 정규화 단계에서 오래된 `jsessionid`/`_csrf` 토큰을 제거하고, 17개 시도를 추론하고, 기관 분류를 보정합니다.

### 2. 비동기 동시성 제어
```python
async with asyncio.TaskGroup() as tg:  # 모든 게시판을 동시에
    for cfg in configs:
        tg.create_task(self._crawl_source(...))

async with self._hosts[host], self._global:  # 호스트별(2) + 전역(8) 세마포어
    async with asyncio.timeout(90):  # 사이트별 전체 타임아웃
        await self._collect(...)
```
- 브라우저는 1개만 띄우고, 게시판마다 `BrowserContext`를 분리합니다(쿠키 격리). 이미지·폰트·미디어 요청은 차단합니다.
- 오류는 `timeout / network / http / selector / parse`로 분류합니다. **일시적 오류(timeout·network·HTTP 429/5xx)만 지수 백오프로 재시도**하고, 404 같은 영구 오류나 셀렉터 오류는 바로 실패로 기록합니다.
- 사이트 하나가 실패해도 전체 실행은 계속되고, 실패는 숨기지 않고 "사이트 상태" 화면에 드러납니다.
- 워커는 SIGTERM/SIGINT를 받으면 진행 중인 run을 `failed`(중단)로 정리하고 브라우저를 닫은 뒤 종료합니다(`docker compose stop` 대응).

### 3. 증분 수집
- `(source_id, external_id)` 유니크 키로 upsert하고 **새로 추가된 건수**를 집계합니다.
- 1페이지가 모두 이미 아는 공고이면 다음 페이지를 보지 않습니다. 페이지 파라미터를 무시하는 사이트(같은 목록 반복)도 감지합니다.
- 게시판의 **첫 수집은 기준선**으로 둡니다. 이후 새로 발견된 공고에만 발견일을 남겨, 목록에 게시일이 없는 공고의 날짜 추정에 씁니다(첫 실행 때 모든 공고가 "오늘 신규"로 몰리는 문제 방지).
  새 글은 목록 1페이지에 올라오므로, 2페이지 이후에서 처음 본 공고는 과거분 보충으로 보고 발견일을 남기지 않습니다.

### 4. 렌더링과 파싱의 분리 → 테스트 가능성
Playwright는 렌더링만 하고, `page.content()`를 **순수 함수** `parse_html_list(html, cfg)`(lxml + cssselect)가 파싱합니다.
그래서 셀렉터·ID·날짜·분류 로직을 HTML 픽스처만으로 빠르게 테스트할 수 있습니다.
엔진 전체는 로컬 HTTP 서버를 대상으로 실제 Chromium을 띄워 통합 테스트합니다. JS 렌더링, iframe, JSON API, 404, 깨진 셀렉터, 증분 수집을 모두 확인합니다.

### 5. 목록 행에서 날짜·마감일 추출, 규칙 기반 공고 분류
- 행 텍스트에서 `2026.11.01 ~ 2026.11.30`, `26.11.09`, `2026년 11월 3일` 등을 찾아 **게시일/접수기간**으로 구분합니다.
- 제목의 `(~12.15)`, `마감 12/20`은 연도를 보정해 마감일로 씁니다.
- 분류는 `강한 일반(공시송달·입찰·결과발표…) → 강한 지원사업(참여기업·바우처…) → 일반 → 지원 → 게시판 성격 기본값` 순서의 키워드 규칙입니다. **분류 근거 키워드**를 함께 저장해 UI에서 확인할 수 있습니다.

### 6. SQLite 활용
- WAL 모드와 `busy_timeout`으로 크롤러(쓰기)와 API(읽기)가 같은 파일을 동시에 씁니다. 크롤러 안에서는 쓰기를 `asyncio.Lock`으로 직렬화합니다.
- **FTS5 trigram** 가상 테이블과 트리거로 한글 제목 부분 검색을 지원합니다(3자 미만은 `LIKE`로 대체).
- 사이트 건강도(최근 상태, 최근 10회 성공률)는 별도 테이블 없이 **윈도 함수**로 계산합니다.
- 모델에 새로 생긴 nullable 컬럼은 기존 DB에 자동으로 추가합니다(가벼운 스키마 진화).

## 빠른 시작

### Docker (권장)
```bash
docker compose up --build        # → http://localhost:8000
```
- 처음 뜰 때 샘플 사이트 15개를 등록하고 첫 수집을 자동으로 실행합니다. 이후 6시간마다 자동으로 수집합니다.
- 전체 사이트 목록 CSV가 있으면 `data/private/SCRAP_SITES.csv`에 두고 볼륨을 비운 뒤 실행하세요(`docker compose down -v`).

### 로컬 개발
요구 사항: [uv](https://docs.astral.sh/uv/), Node.js 22+

```bash
make install     # uv sync + Chromium + npm ci
make seed        # 샘플 사이트 15개 등록 (또는 make import CSV=경로)
make crawl       # 바로 수집 (진행률 표시)
make dev         # API(:8000) + 워커 + 웹(:5173) 동시 실행 → http://localhost:5173
```

### 크롤러 CLI
```bash
uv run crawler import-csv data/SCRAP_SITES.csv        # 레거시 CSV 정규화 → DB
uv run crawler seed                                   # 샘플 설정 등록
uv run crawler run --region 경기 --max-pages 1        # 범위 지정 수집
uv run crawler run --source 246 --source 251          # 특정 게시판만
uv run crawler worker                                 # 대시보드 요청 처리 워커
uv run crawler reclassify                             # 분류 규칙 변경 후 재분류
uv run crawler export-sample 246 251 ...              # 공개용 샘플 설정 내보내기
```

주요 환경 변수: `DATABASE_PATH`(기본 `data/scrap.db`), `CRAWL_CONCURRENCY`(8), `CRAWL_PER_HOST`(2), `CRAWL_MAX_PAGES`(2), `CRAWL_SCHEDULE_MINUTES`(0=끔)

## 테스트
```bash
make test        # pytest: core / crawler(단위 + Playwright 통합) / backend(API, SSE) + vitest
make lint        # ruff + oxlint
```
GitHub Actions(`.github/workflows/ci.yml`)에서 같은 테스트·린트와 프론트엔드 빌드를 돌립니다.

## 프로젝트 구조
```
├── core/        공유 DB 스키마 (SQLModel 테이블, init_db: WAL · FTS5 · 컬럼 자동 추가)
├── crawler/
│   ├── src/crawler/sites/    CSV → SiteConfig 정규화, 지역 추론
│   ├── src/crawler/engine/   browser · fetchers · runner · parser · extract · classify
│   ├── src/crawler/store.py  upsert · 결과 기록 · 작업 큐
│   └── seeds/                공개 샘플 사이트 설정 (15개)
├── backend/     FastAPI (stats · announcements · sources · runs[SSE] · meta)
├── frontend/    React 대시보드 (OpenAPI → TS 타입 자동 생성: npm run gen:api)
├── tests/       core · crawler(fixtures 포함) · backend
└── docker/      backend(프론트 빌드 포함) · crawler(Chromium 포함) 이미지
```

## 한계와 다음 단계
- 목록 페이지만 수집합니다. 본문·첨부파일은 원문 링크로 확인합니다.
- 공고 분류는 키워드 규칙이라 오분류가 있을 수 있습니다. 근거 키워드를 보고 `classify_rules.py`를 고친 뒤 `reclassify`를 실행합니다.
- 게시판마다 최근 몇 페이지만 수집하므로 일별 추이에서 오래된 날짜는 일부만 반영됩니다. 수집을 거듭하면 점점 채워집니다.
- 사이트 개편으로 셀렉터가 깨지면 "사이트 상태"에 `0건`/`오류`로 나타납니다. 이 경우 설정만 고치면 됩니다.
