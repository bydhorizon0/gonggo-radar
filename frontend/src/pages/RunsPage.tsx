import { ArrowLeft, Play, Radio } from 'lucide-react'
import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'

import type { CrawlResult, ResultStatus, Run } from '../api/client'
import { isActiveRun, useRun, useRunResults, useRuns } from '../api/queries'
import { useRunEvents } from '../api/useRunEvents'
import { BarList } from '../charts/BarList'
import { ChartCard } from '../charts/ChartCard'
import { ColumnChart } from '../charts/ColumnChart'
import { RunNowDialog } from '../components/RunNowDialog'
import { ResultBadge, RunBadge } from '../components/status'
import { HEALTH_META } from '../components/statusMeta'
import { Button, Card, CardHeader, EmptyState, ErrorState, PageHeader, Select, Skeleton } from '../components/ui'
import { cx } from '../lib/cx'
import { fmtDateTime, fmtDuration, fmtNumber, fmtPercent, fmtRelative } from '../lib/format'

const TRIGGER_LABEL: Record<string, string> = { manual: '대시보드', schedule: '스케줄', cli: 'CLI' }
const ERROR_LABEL: Record<string, string> = {
  timeout: '시간 초과',
  network: '네트워크',
  http: 'HTTP 오류',
  selector: '셀렉터 오류',
  parse: '파싱 오류',
  unknown: '기타',
}

function describeParams(params: Record<string, unknown>): string {
  const parts: string[] = []
  if (params.category) parts.push(String(params.category))
  if (params.region) parts.push(String(params.region))
  if (Array.isArray(params.source_ids)) parts.push(`게시판 ${params.source_ids.length}개`)
  if (params.limit) parts.push(`최대 ${params.limit}개`)
  if (params.max_pages) parts.push(`${params.max_pages}페이지`)
  return parts.length ? parts.join(' · ') : '전체'
}

function ProgressBar({ run }: { run: Run }) {
  const total = Math.max(run.total_sources, 1)
  const seg = (n: number) => `${(n / total) * 100}%`
  return (
    <div>
      <div
        className="flex h-2.5 gap-[2px] overflow-hidden rounded-full bg-surface-2"
        role="progressbar"
        aria-valuemin={0}
        aria-valuemax={run.total_sources}
        aria-valuenow={run.done_sources}
        aria-label="수집 진행률"
      >
        {run.ok_count > 0 && <span className="bg-good" style={{ width: seg(run.ok_count) }} />}
        {run.empty_count > 0 && <span className="bg-warning" style={{ width: seg(run.empty_count) }} />}
        {run.error_count > 0 && <span className="bg-critical" style={{ width: seg(run.error_count) }} />}
      </div>
      <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-ink-2">
        <span className="tabular font-medium text-ink">
          {fmtNumber(run.done_sources)} / {fmtNumber(run.total_sources)} 사이트
        </span>
        <span className="flex items-center gap-1">
          <span className="size-2 rounded-full bg-good" />
          정상 {fmtNumber(run.ok_count)}
        </span>
        <span className="flex items-center gap-1">
          <span className="size-2 rounded-full bg-warning" />
          0건 {fmtNumber(run.empty_count)}
        </span>
        <span className="flex items-center gap-1">
          <span className="size-2 rounded-full bg-critical" />
          오류 {fmtNumber(run.error_count)}
        </span>
        <span>신규 공고 {fmtNumber(run.new_items)}건</span>
      </div>
    </div>
  )
}

function LiveFeed({ feed }: { feed: CrawlResult[] }) {
  if (!feed.length) return <p className="py-6 text-center text-xs text-ink-3">첫 결과를 기다리는 중…</p>
  return (
    <ul className="max-h-80 divide-y divide-line overflow-y-auto" aria-live="polite">
      {feed.map((r) => (
        <li key={r.id} className="flex items-center gap-3 py-2 text-sm">
          <ResultBadge status={r.status} />
          <span className="min-w-0 flex-1 truncate">{r.org_name}</span>
          <span className="tabular shrink-0 text-xs text-ink-2">
            {r.status === 'error' ? ERROR_LABEL[r.error_type ?? 'unknown'] : `${fmtNumber(r.items_found)}건 · 신규 ${fmtNumber(r.items_new)}`}
          </span>
          <span className="tabular w-12 shrink-0 text-right text-xs text-ink-3">{(r.duration_ms / 1000).toFixed(1)}s</span>
        </li>
      ))}
    </ul>
  )
}

export function RunsPage() {
  const runs = useRuns(30)
  const [open, setOpen] = useState(false)
  const navigate = useNavigate()
  const active = runs.data?.find((r) => isActiveRun(r.status))

  return (
    <>
      <PageHeader
        title="수집 실행"
        description="대시보드에서 요청한 수집은 SQLite 작업 큐를 거쳐 크롤러 워커가 실행합니다."
        action={
          <Button variant="primary" onClick={() => setOpen(true)} disabled={!!active}>
            <Play className="size-4" />
            지금 수집
          </Button>
        }
      />
      {active && (
        <Card className="mb-3 border-accent/40 px-5 py-4">
          <div className="mb-3 flex items-center gap-2">
            <RunBadge status={active.status} />
            <Link to={`/runs/${active.id}`} className="text-sm font-semibold hover:underline">
              #{active.id} 실시간 보기 →
            </Link>
          </div>
          <ProgressBar run={active} />
        </Card>
      )}
      <Card>
        {runs.isError ? (
          <ErrorState error={runs.error} />
        ) : runs.isPending ? (
          <div className="space-y-2 p-4">
            {Array.from({ length: 6 }, (_, i) => (
              <Skeleton key={i} className="h-10" />
            ))}
          </div>
        ) : runs.data.length === 0 ? (
          <EmptyState title="실행 이력이 없습니다">‘지금 수집’ 또는 CLI(`uv run crawler run`)로 수집을 시작하세요.</EmptyState>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[820px] text-sm">
              <thead className="border-b border-line text-left text-xs text-ink-2">
                <tr>
                  <th className="px-5 py-2.5 font-medium">실행</th>
                  <th className="px-3 py-2.5 font-medium">상태</th>
                  <th className="px-3 py-2.5 font-medium">범위</th>
                  <th className="px-3 py-2.5 font-medium">시작</th>
                  <th className="px-3 py-2.5 text-right font-medium">소요</th>
                  <th className="px-3 py-2.5 text-right font-medium">사이트</th>
                  <th className="px-3 py-2.5 text-right font-medium">성공률</th>
                  <th className="px-5 py-2.5 text-right font-medium">신규 공고</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {runs.data.map((r) => (
                  <tr key={r.id} className="cursor-pointer hover:bg-surface-2" onClick={() => void navigate(`/runs/${r.id}`)}>
                    <td className="px-5 py-2.5">
                      <Link to={`/runs/${r.id}`} className="font-semibold hover:underline" onClick={(e) => e.stopPropagation()}>
                        #{r.id}
                      </Link>
                      <span className="ml-2 text-xs text-ink-2">{TRIGGER_LABEL[r.trigger] ?? r.trigger}</span>
                    </td>
                    <td className="px-3 py-2.5">
                      <RunBadge status={r.status} />
                    </td>
                    <td className="px-3 py-2.5 text-xs text-ink-2">{describeParams(r.params)}</td>
                    <td className="px-3 py-2.5 text-xs text-ink-2" title={fmtDateTime(r.started_at ?? r.queued_at)}>
                      {fmtRelative(r.started_at ?? r.queued_at)}
                    </td>
                    <td className="px-3 py-2.5 text-right text-xs">{fmtDuration(r.duration_sec)}</td>
                    <td className="tabular px-3 py-2.5 text-right">
                      {fmtNumber(r.done_sources)}
                      <span className="text-ink-3">/{fmtNumber(r.total_sources)}</span>
                    </td>
                    <td className="tabular px-3 py-2.5 text-right">{fmtPercent(r.success_rate)}</td>
                    <td className="tabular px-5 py-2.5 text-right font-medium">{fmtNumber(r.new_items)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
      <RunNowDialog open={open} onClose={() => setOpen(false)} />
    </>
  )
}

const DURATION_BUCKETS = [
  { max: 2, label: '~2초' },
  { max: 5, label: '2~5초' },
  { max: 10, label: '5~10초' },
  { max: 20, label: '10~20초' },
  { max: 40, label: '20~40초' },
  { max: Infinity, label: '40초~' },
]

export function RunDetailPage() {
  const id = Number(useParams().runId)
  const runQuery = useRun(id)
  const active = isActiveRun(runQuery.data?.status)
  const stream = useRunEvents(active ? id : null)
  const results = useRunResults(id, active)
  const [status, setStatus] = useState<ResultStatus | ''>('')
  const qc = useQueryClient()
  const wasActive = useRef(active)

  // 폴링이 SSE의 'done'보다 먼저 종료를 보면 스트림이 닫혀 마지막 결과를 놓칠 수 있다.
  // 실행 중 → 종료로 바뀌는 순간 관련 데이터를 모두 다시 받는다.
  useEffect(() => {
    if (wasActive.current && !active) void qc.invalidateQueries()
    wasActive.current = active
  }, [active, qc])

  const run = stream.run && active ? stream.run : runQuery.data
  const rows = useMemo(
    () => (results.data ?? []).filter((r) => !status || r.status === status),
    [results.data, status],
  )
  const durationData = useMemo(() => {
    const counts = DURATION_BUCKETS.map(() => 0)
    for (const r of results.data ?? []) {
      const sec = r.duration_ms / 1000
      counts[DURATION_BUCKETS.findIndex((b) => sec < b.max)]++
    }
    return DURATION_BUCKETS.map((b, i) => ({ key: b.label, label: b.label, value: counts[i] }))
  }, [results.data])

  if (runQuery.isError) {
    return (
      <Card>
        <ErrorState error={runQuery.error} />
      </Card>
    )
  }
  const errorTypes = runQuery.data?.error_types ?? []

  return (
    <>
      <Link to="/runs" className="mb-3 inline-flex items-center gap-1 text-xs text-ink-2 hover:text-ink">
        <ArrowLeft className="size-3.5" />
        실행 이력
      </Link>
      <PageHeader
        title={`수집 실행 #${id}`}
        description={
          run
            ? `${TRIGGER_LABEL[run.trigger] ?? run.trigger} · ${describeParams(run.params)} · ${fmtDateTime(run.started_at ?? run.queued_at)} 시작`
            : undefined
        }
        action={
          run && (
            <div className="flex items-center gap-2">
              {active && (
                <span className={cx('flex items-center gap-1 text-xs', stream.connected ? 'text-good-ink' : 'text-ink-3')}>
                  <Radio className="size-3.5" />
                  {stream.connected ? '실시간 연결됨' : '연결 중…'}
                </span>
              )}
              <RunBadge status={run.status} />
            </div>
          )
        }
      />
      {!run ? (
        <Skeleton className="h-40" />
      ) : (
        <>
          <Card className="px-5 py-4">
            <div className="mb-3 grid grid-cols-2 gap-4 sm:grid-cols-4">
              <div>
                <div className="text-xs text-ink-2">성공률</div>
                <div className="text-2xl font-semibold">{fmtPercent(run.success_rate)}</div>
              </div>
              <div>
                <div className="text-xs text-ink-2">신규 공고</div>
                <div className="tabular text-2xl font-semibold">{fmtNumber(run.new_items)}</div>
              </div>
              <div>
                <div className="text-xs text-ink-2">소요 시간</div>
                <div className="text-2xl font-semibold">{active ? '진행 중' : fmtDuration(run.duration_sec)}</div>
              </div>
              <div>
                <div className="text-xs text-ink-2">사이트당 평균</div>
                <div className="text-2xl font-semibold">
                  {results.data?.length
                    ? `${(results.data.reduce((s, r) => s + r.duration_ms, 0) / results.data.length / 1000).toFixed(1)}초`
                    : '–'}
                </div>
              </div>
            </div>
            <ProgressBar run={run} />
            {run.error_message && (
              <p className="mt-3 rounded-lg bg-critical-soft px-3 py-2 text-xs text-critical-ink">{run.error_message}</p>
            )}
          </Card>

          {active && (
            <Card className="mt-3">
              <CardHeader title="실시간 결과" subtitle="Server-Sent Events로 사이트별 결과가 도착하는 대로 표시됩니다" />
              <div className="px-5 pb-3">
                <LiveFeed feed={stream.feed} />
              </div>
            </Card>
          )}

          <div className="mt-3 grid gap-3 lg:grid-cols-2">
            <ChartCard
              title="사이트별 소요 시간 분포"
              subtitle="페이지 렌더링 + 재시도 포함"
              columns={[
                { key: 'bucket', label: '구간' },
                { key: 'count', label: '사이트 수', numeric: true },
              ]}
              rows={durationData.map((d) => ({ bucket: d.label, count: fmtNumber(d.value) }))}
            >
              <ColumnChart data={durationData} height={200} unit="개" ariaLabel="사이트별 수집 소요 시간 분포" />
            </ChartCard>
            <ChartCard
              title="오류 유형"
              subtitle="재시도 후에도 실패한 사이트"
              columns={[
                { key: 'type', label: '유형' },
                { key: 'count', label: '사이트 수', numeric: true },
              ]}
              rows={errorTypes.map((e) => ({ type: ERROR_LABEL[e.key] ?? e.key, count: fmtNumber(e.count) }))}
            >
              {errorTypes.length === 0 ? (
                <EmptyState title="오류 없음" />
              ) : (
                <BarList
                  unit="개"
                  labelWidth="w-20"
                  items={errorTypes.map((e) => ({ key: e.key, label: ERROR_LABEL[e.key] ?? e.key, value: e.count }))}
                />
              )}
            </ChartCard>
          </div>

          <Card className="mt-3">
            <CardHeader
              title="사이트별 결과"
              subtitle={results.data ? `${fmtNumber(rows.length)}개` : undefined}
              action={
                <Select label="결과 필터" value={status} onChange={(e) => setStatus(e.target.value as ResultStatus | '')}>
                  <option value="">전체 결과</option>
                  {(['ok', 'empty', 'error'] as ResultStatus[]).map((s) => (
                    <option key={s} value={s}>
                      {HEALTH_META[s].label}
                    </option>
                  ))}
                </Select>
              }
            />
            <div className="max-h-[560px] overflow-auto">
              <table className="w-full min-w-[720px] text-sm">
                <thead className="sticky top-0 border-b border-line bg-surface text-left text-xs text-ink-2">
                  <tr>
                    <th className="px-5 py-2.5 font-medium">게시판</th>
                    <th className="px-3 py-2.5 font-medium">결과</th>
                    <th className="px-3 py-2.5 font-medium">메시지</th>
                    <th className="px-3 py-2.5 text-right font-medium">페이지</th>
                    <th className="px-3 py-2.5 text-right font-medium">공고/신규</th>
                    <th className="px-5 py-2.5 text-right font-medium">소요</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {rows.map((r) => (
                    <tr key={r.id} className="hover:bg-surface-2">
                      <td className="max-w-72 px-5 py-2">
                        <Link to={`/sources?id=${r.source_id}`} className="block truncate hover:underline">
                          {r.org_name}
                        </Link>
                        {r.board_name && <div className="truncate text-xs text-ink-2">{r.board_name}</div>}
                      </td>
                      <td className="px-3 py-2">
                        <ResultBadge status={r.status} />
                      </td>
                      <td className="max-w-64 truncate px-3 py-2 text-xs text-ink-2" title={r.error_message ?? undefined}>
                        {r.error_type ? `${ERROR_LABEL[r.error_type]} · ` : ''}
                        {r.error_message ?? ''}
                      </td>
                      <td className="tabular px-3 py-2 text-right">{r.pages_fetched}</td>
                      <td className="tabular px-3 py-2 text-right">
                        {fmtNumber(r.items_found)} / {fmtNumber(r.items_new)}
                      </td>
                      <td className="tabular px-5 py-2 text-right">{(r.duration_ms / 1000).toFixed(1)}s</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {results.data && rows.length === 0 && <EmptyState title="결과가 없습니다" />}
            </div>
          </Card>
        </>
      )}
    </>
  )
}
