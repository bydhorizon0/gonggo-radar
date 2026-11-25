import { ExternalLink, Search, X } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router'

import type { SourceHealth } from '../api/client'
import { useFilters, useSource, useSources, useToggleSource } from '../api/queries'
import { AnnouncementLine } from '../components/announcement'
import { Pagination } from '../components/Pagination'
import { HealthBadge, HistoryDots, ResultBadge } from '../components/status'
import { HEALTH_META } from '../components/statusMeta'
import { Card, EmptyState, ErrorState, PageHeader, Select, Skeleton, Switch } from '../components/ui'
import { cx } from '../lib/cx'
import { fmtDateTime, fmtNumber, fmtPercent, fmtRelative } from '../lib/format'

const PAGE_SIZE = 25
const HEALTH_ORDER: SourceHealth[] = ['ok', 'empty', 'error', 'unknown', 'disabled']
const ERROR_LABEL: Record<string, string> = {
  timeout: '시간 초과',
  network: '네트워크',
  http: 'HTTP 오류',
  selector: '셀렉터 오류',
  parse: '파싱 오류',
  unknown: '기타 오류',
}

function SourceDrawer({ id, onClose }: { id: number; onClose: () => void }) {
  const detail = useSource(id)
  const toggle = useToggleSource()
  const s = detail.data

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  return (
    <div className="fixed inset-0 z-30 flex justify-end" role="dialog" aria-modal="true" aria-label="게시판 상세">
      <button type="button" className="absolute inset-0 bg-black/30" onClick={onClose} aria-label="닫기" />
      <aside className="relative flex h-full w-full max-w-xl flex-col overflow-y-auto border-l border-line bg-surface shadow-2xl">
        <header className="sticky top-0 z-10 flex items-start justify-between gap-3 border-b border-line bg-surface px-5 py-4">
          {s ? (
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <h2 className="truncate text-base font-semibold">{s.org_name}</h2>
                <HealthBadge health={s.health} />
              </div>
              <p className="mt-0.5 text-xs text-ink-2">
                #{s.id} · {s.category} · {s.region}
                {s.board_name ? ` · ${s.board_name}` : ''}
              </p>
            </div>
          ) : (
            <Skeleton className="h-10 w-48" />
          )}
          <button type="button" onClick={onClose} className="rounded-md p-1 text-ink-2 hover:bg-surface-2" aria-label="닫기">
            <X className="size-5" />
          </button>
        </header>
        {detail.isError && <ErrorState error={detail.error} />}
        {s && (
          <div className="flex flex-col gap-5 px-5 py-4 text-sm">
            {s.last_error_message && s.health !== 'ok' && (
              <div className="rounded-lg bg-critical-soft px-3 py-2.5 text-xs text-critical-ink">
                <div className="font-semibold">
                  {s.last_error_type ? ERROR_LABEL[s.last_error_type] : '최근 메시지'}
                </div>
                <div className="mt-0.5 break-all">{s.last_error_message}</div>
              </div>
            )}
            <dl className="grid grid-cols-3 gap-3">
              <div>
                <dt className="text-xs text-ink-2">최근 10회 성공률</dt>
                <dd className="mt-0.5 text-lg font-semibold">{fmtPercent(s.success_rate)}</dd>
              </div>
              <div>
                <dt className="text-xs text-ink-2">수집 공고</dt>
                <dd className="tabular mt-0.5 text-lg font-semibold">{fmtNumber(s.announcement_count)}</dd>
              </div>
              <div>
                <dt className="text-xs text-ink-2">마지막 성공</dt>
                <dd className="mt-0.5 text-sm font-medium">{fmtRelative(s.last_success_at)}</dd>
              </div>
            </dl>
            <div className="flex items-center justify-between rounded-lg border border-line px-3 py-2.5">
              <div>
                <div className="font-medium">수집 대상에 포함</div>
                <div className="text-xs text-ink-2">끄면 다음 수집부터 제외됩니다</div>
              </div>
              <Switch
                checked={s.enabled}
                label="수집 대상 포함"
                disabled={toggle.isPending}
                onChange={(enabled) => toggle.mutate({ id: s.id, enabled })}
              />
            </div>
            <section>
              <h3 className="mb-2 text-xs font-semibold text-ink-2">수집 설정</h3>
              <dl className="grid grid-cols-[88px_1fr] gap-x-3 gap-y-1.5 text-xs">
                <dt className="text-ink-2">목록 URL</dt>
                <dd className="min-w-0">
                  <a href={s.list_url.replace(/\{[^}]+\}/g, '1')} target="_blank" rel="noreferrer" className="break-all text-accent-ink hover:underline">
                    {s.list_url}
                    <ExternalLink className="ml-1 inline size-3" />
                  </a>
                </dd>
                <dt className="text-ink-2">수집 방식</dt>
                <dd>{s.fetch_mode === 'html' ? 'HTML 렌더링 (Playwright)' : `JSON API (${s.fetch_mode === 'api_post' ? 'POST' : 'GET'})`}</dd>
                {(
                  [
                    ['목록', s.list_selector],
                    ['제목', s.title_selector],
                    ['ID', s.id_selector],
                    ['ID 속성', s.id_attr],
                    ['ID 패턴', s.id_pattern],
                  ] as const
                )
                  .filter(([, v]) => v)
                  .map(([k, v]) => (
                    <div key={k} className="contents">
                      <dt className="text-ink-2">{k}</dt>
                      <dd>
                        <code className="rounded bg-surface-2 px-1.5 py-0.5 font-mono text-[11px] break-all">{v}</code>
                      </dd>
                    </div>
                  ))}
                {s.note && (
                  <>
                    <dt className="text-ink-2">비고</dt>
                    <dd className="text-ink-2">{s.note}</dd>
                  </>
                )}
              </dl>
            </section>
            <section>
              <h3 className="mb-2 text-xs font-semibold text-ink-2">최근 수집 결과</h3>
              {s.recent_results.length === 0 ? (
                <p className="text-xs text-ink-3">이력 없음</p>
              ) : (
                <table className="w-full text-xs">
                  <thead className="text-left text-ink-2">
                    <tr>
                      <th className="py-1 font-medium">시각</th>
                      <th className="py-1 font-medium">결과</th>
                      <th className="py-1 text-right font-medium">공고/신규</th>
                      <th className="py-1 text-right font-medium">소요</th>
                    </tr>
                  </thead>
                  <tbody>
                    {s.recent_results.map((r) => (
                      <tr key={r.id} className="border-t border-line">
                        <td className="py-1.5">{fmtDateTime(r.finished_at)}</td>
                        <td className="py-1.5" title={r.error_message ?? undefined}>
                          <ResultBadge status={r.status} />
                        </td>
                        <td className="tabular py-1.5 text-right">
                          {fmtNumber(r.items_found)} / {fmtNumber(r.items_new)}
                        </td>
                        <td className="tabular py-1.5 text-right">{(r.duration_ms / 1000).toFixed(1)}s</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </section>
            <section className="-mx-5">
              <h3 className="mb-1 px-5 text-xs font-semibold text-ink-2">최근 공고</h3>
              {s.recent_announcements.length === 0 ? (
                <p className="px-5 text-xs text-ink-3">수집된 공고 없음</p>
              ) : (
                <ul className="divide-y divide-line">
                  {s.recent_announcements.map((a) => (
                    <AnnouncementLine key={a.id} item={a} />
                  ))}
                </ul>
              )}
            </section>
          </div>
        )}
      </aside>
    </div>
  )
}

export function SourcesPage() {
  const [params, setParams] = useSearchParams()
  const filters = useFilters()
  const toggle = useToggleSource()
  const [q, setQ] = useState('')
  const [page, setPage] = useState(1)
  const health = (params.get('health') || undefined) as SourceHealth | undefined
  const category = params.get('category') || undefined
  const region = params.get('region') || undefined
  const selected = params.get('id') ? Number(params.get('id')) : null

  const sources = useSources({ category, region })
  const setParam = (key: string, value: string | undefined) => {
    if (key !== 'id') setPage(1)
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev)
        if (value) next.set(key, value)
        else next.delete(key)
        return next
      },
      { replace: key !== 'id' },
    )
  }

  // 검색/상태 필터는 463개 정도라 클라이언트에서 처리한다.
  const filtered = useMemo(() => {
    const term = q.trim().toLowerCase()
    return (sources.data?.items ?? []).filter(
      (s) =>
        (!health || s.health === health) &&
        (!term || `${s.org_name} ${s.board_name ?? ''} ${s.org_code}`.toLowerCase().includes(term)),
    )
  }, [sources.data, health, q])

  const summary = sources.data?.summary
  const total = sources.data?.items.length ?? 0
  const pageItems = filtered.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE)

  return (
    <>
      <PageHeader
        title="사이트 상태"
        description="게시판별 최근 수집 결과. 셀렉터가 깨지거나 사이트가 개편되면 여기서 바로 드러납니다."
      />

      <div className="mb-3 flex flex-wrap gap-2" role="radiogroup" aria-label="상태 필터">
        {([undefined, ...HEALTH_ORDER] as (SourceHealth | undefined)[]).map((h) => {
          const meta = h ? HEALTH_META[h] : null
          const count = h ? (summary?.[h] ?? 0) : total
          const Icon = meta?.icon
          const active = health === h
          return (
            <button
              key={h ?? 'all'}
              type="button"
              role="radio"
              aria-checked={active}
              onClick={() => setParam('health', h)}
              className={cx(
                'flex items-center gap-2 rounded-xl border px-3.5 py-2 text-left transition-colors',
                active ? 'border-accent bg-accent-soft' : 'border-line bg-surface hover:bg-surface-2',
              )}
            >
              {Icon && (
                <Icon
                  className={cx(
                    'size-4',
                    meta?.tone === 'good' && 'text-good',
                    meta?.tone === 'warning' && 'text-warning',
                    meta?.tone === 'critical' && 'text-critical',
                    meta?.tone === 'neutral' && 'text-ink-3',
                  )}
                  aria-hidden
                />
              )}
              <span className="text-xs text-ink-2">{meta?.label ?? '전체'}</span>
              <span className="tabular text-sm font-semibold">{fmtNumber(count)}</span>
            </button>
          )
        })}
      </div>

      <Card>
        <div className="flex flex-wrap items-center gap-2 border-b border-line px-4 py-3">
          <label className="relative min-w-[220px] flex-1">
            <span className="sr-only">기관 검색</span>
            <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-ink-3" />
            <input
              type="search"
              value={q}
              onChange={(e) => {
                setQ(e.target.value)
                setPage(1)
              }}
              placeholder="기관명·게시판 검색"
              className="h-9 w-full rounded-lg border border-line bg-surface pr-3 pl-9 text-sm placeholder:text-ink-3 focus-visible:outline-2 focus-visible:outline-accent"
            />
          </label>
          <Select label="기관 분류" value={category ?? ''} onChange={(e) => setParam('category', e.target.value || undefined)}>
            <option value="">모든 분류</option>
            {filters.data?.categories.map((c) => (
              <option key={c.key} value={c.key}>
                {c.key} ({c.count})
              </option>
            ))}
          </Select>
          <Select label="지역" value={region ?? ''} onChange={(e) => setParam('region', e.target.value || undefined)}>
            <option value="">모든 지역</option>
            {filters.data?.regions.map((r) => (
              <option key={r.key} value={r.key}>
                {r.key} ({r.count})
              </option>
            ))}
          </Select>
        </div>

        {sources.isError ? (
          <ErrorState error={sources.error} />
        ) : sources.isPending ? (
          <div className="space-y-2 p-4">
            {Array.from({ length: 10 }, (_, i) => (
              <Skeleton key={i} className="h-10" />
            ))}
          </div>
        ) : filtered.length === 0 ? (
          <EmptyState title="조건에 맞는 게시판이 없습니다" />
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[860px] text-sm">
                <thead className="border-b border-line text-left text-xs text-ink-2">
                  <tr>
                    <th className="px-5 py-2.5 font-medium">기관 · 게시판</th>
                    <th className="px-3 py-2.5 font-medium">분류</th>
                    <th className="px-3 py-2.5 font-medium">상태</th>
                    <th className="px-3 py-2.5 font-medium">최근 10회</th>
                    <th className="px-3 py-2.5 text-right font-medium">성공률</th>
                    <th className="px-3 py-2.5 font-medium">마지막 성공</th>
                    <th className="px-3 py-2.5 text-right font-medium">공고</th>
                    <th className="px-5 py-2.5 text-right font-medium">수집</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {pageItems.map((s) => (
                    <tr
                      key={s.id}
                      onClick={() => setParam('id', String(s.id))}
                      className={cx('cursor-pointer hover:bg-surface-2', !s.enabled && 'text-ink-3')}
                    >
                      <td className="max-w-80 px-5 py-2.5">
                        <button type="button" className="block max-w-full truncate text-left font-medium hover:underline" onClick={() => setParam('id', String(s.id))}>
                          {s.org_name}
                        </button>
                        <div className="truncate text-xs text-ink-2">
                          {s.region}
                          {s.board_name ? ` · ${s.board_name}` : ''}
                          {s.fetch_mode !== 'html' ? ' · API' : ''}
                        </div>
                      </td>
                      <td className="px-3 py-2.5 text-xs text-ink-2">{s.category}</td>
                      <td className="px-3 py-2.5" title={s.last_error_message ?? undefined}>
                        <HealthBadge health={s.health} />
                      </td>
                      <td className="px-3 py-2.5">
                        <HistoryDots history={s.history} />
                      </td>
                      <td className="tabular px-3 py-2.5 text-right">{fmtPercent(s.success_rate)}</td>
                      <td className="px-3 py-2.5 text-xs text-ink-2">{fmtRelative(s.last_success_at)}</td>
                      <td className="tabular px-3 py-2.5 text-right">{fmtNumber(s.announcement_count)}</td>
                      <td className="px-5 py-2.5 text-right">
                        <Switch
                          checked={s.enabled}
                          label={`${s.org_name} 수집 포함`}
                          disabled={toggle.isPending}
                          onChange={(enabled) => toggle.mutate({ id: s.id, enabled })}
                        />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="border-t border-line">
              <Pagination page={page} size={PAGE_SIZE} total={filtered.length} onChange={setPage} />
            </div>
          </>
        )}
      </Card>
      {selected !== null && <SourceDrawer id={selected} onClose={() => setParam('id', undefined)} />}
    </>
  )
}
