# frontend

공고 레이더 대시보드 (React 19 + TypeScript + Vite + Tailwind CSS v4 + TanStack Query + Recharts).

```bash
npm ci
npm run dev       # http://localhost:5173 (/api → http://127.0.0.1:8000 프록시)
npm run build     # dist/ → FastAPI가 함께 서빙
npm test          # vitest (날짜·숫자 포맷 유틸)
npm run gen:api   # 백엔드 OpenAPI 스키마로 src/api/schema.d.ts 재생성
```

- `src/api/` — openapi-fetch 클라이언트, React Query 훅, SSE 훅(`useRunEvents`)
- `src/pages/` — 개요 · 공고 탐색 · 사이트 상태 · 수집 실행
- `src/charts/` — 단일 시리즈 막대/가로 막대 + 표 보기 카드
- 색 토큰은 `src/index.css`에서 라이트/다크를 각각 지정합니다.
