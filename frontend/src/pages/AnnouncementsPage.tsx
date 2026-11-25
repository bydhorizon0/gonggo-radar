import { ExternalLink, RotateCcw, Search } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router'

import type { ApplyStatus } from '../api/client'
import { useAnnouncements, useFilters } from '../api/queries'
import { DeadlineChip, KindBadge } from '../components/announcement'
import { Pagination } from '../components/Pagination'
import { Badge, Button, Card, EmptyState, ErrorState, PageHeader, Select, Skeleton } from '../components/ui'
import { cx } from '../lib/cx'
import { fmtDay, fmtNumber } from '../lib/format'
import { KIND_LABEL, useKind } from '../lib/useKind'

const PAGE_SIZE = 20
const FILTER_KEYS = ['q', 'category', 'region', 'status', 'sort'] as const

export function AnnouncementsPage() {
  const [kind] = useKind()
  const [params, setParams] = useSearchParams()
  const filters = useFilters()
  const urlQ = params.get('q') ?? ''
  const [search, setSearch] = useState(urlQ)
  const [syncedQ, setSyncedQ] = useState(urlQ)
  const searchTimer = useRef<number | undefined>(undefined)

  // URL의 검색어가 바깥에서 바뀌면(사이드바 이동, 뒤로 가기, 초기화) 입력창도 맞춘다.
  if (urlQ !== syncedQ) {
    setSyncedQ(urlQ)
    setSearch(urlQ)
  }
  // 페이지를 떠나면 대기 중인 검색 반영을 취소한다(다른 화면에서 되돌아오지 않도록).
  useEffect(() => () => window.clearTimeout(searchTimer.current), [])

  const get = (k: string) => params.get(k) ?? ''
  const page = Number(params.get('page') ?? '1') || 1

  // 디바운스 타이머가 늦게 실행돼도 그 사이 바뀐 필터를 덮어쓰지 않도록 항상 현재 URL에서 시작한다.
  const update = (patch: Record<string, string>) =>
    setParams(
      () => {
        const next = new URLSearchParams(window.location.search)
        for (const [k, v] of Object.entries(patch)) {
          if (v) next.set(k, v)
          else next.delete(k)
        }
        if (!('page' in patch)) next.delete('page')
        return next
      },
      { replace: true },
    )

  const query = {
    kind,
    q: get('q').trim() || undefined,
    category: get('category') || undefined,
    region: get('region') || undefined,
    status: (get('status') || undefined) as ApplyStatus | undefined,
    sort: (get('sort') || 'latest') as 'latest' | 'deadline',
    page,
    size: PAGE_SIZE,
  }
  const result = useAnnouncements(query)
  const hasFilters = FILTER_KEYS.some((k) => params.get(k))

  return (
    <>
      <PageHeader
        title="공고 탐색"
        description={
          result.data
            ? `${KIND_LABEL[kind]} ${fmtNumber(result.data.total)}건 · 제목은 3글자 이상이면 전문 검색(FTS5 trigram)으로 찾습니다`
            : '수집된 공고를 검색하고 필터링합니다'
        }
      />
      <Card>
        <div className="flex flex-wrap items-center gap-2 border-b border-line px-4 py-3">
          <label className="relative min-w-[220px] flex-1">
            <span className="sr-only">제목 검색</span>
            <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-ink-3" />
            <input
              type="search"
              value={search}
              onChange={(e) => {
                const value = e.target.value
                setSearch(value)
                // 입력이 멈추고 300ms 뒤에 URL(=검색 조건)을 갱신한다.
                window.clearTimeout(searchTimer.current)
                searchTimer.current = window.setTimeout(() => update({ q: value }), 300)
              }}
              placeholder="제목 검색 (예: 바우처, 스마트공장)"
              className="h-9 w-full rounded-lg border border-line bg-surface pr-3 pl-9 text-sm text-ink placeholder:text-ink-3 focus-visible:outline-2 focus-visible:outline-accent"
            />
          </label>
          <Select label="기관 분류" value={get('category')} onChange={(e) => update({ category: e.target.value })}>
            <option value="">모든 분류</option>
            {filters.data?.categories.map((c) => (
              <option key={c.key} value={c.key}>
                {c.key}
              </option>
            ))}
          </Select>
          <Select label="지역" value={get('region')} onChange={(e) => update({ region: e.target.value })}>
            <option value="">모든 지역</option>
            {filters.data?.regions.map((r) => (
              <option key={r.key} value={r.key}>
                {r.key}
              </option>
            ))}
          </Select>
          <Select label="접수 상태" value={get('status')} onChange={(e) => update({ status: e.target.value })}>
            <option value="">접수 상태 전체</option>
            <option value="open">접수 중</option>
            <option value="closed">마감</option>
            <option value="unknown">기간 미표시</option>
          </Select>
          <Select label="정렬" value={get('sort') || 'latest'} onChange={(e) => update({ sort: e.target.value === 'latest' ? '' : e.target.value })}>
            <option value="latest">최신 게시순</option>
            <option value="deadline">마감 임박순</option>
          </Select>
          {hasFilters && (
            <Button
              variant="ghost"
              size="sm"
              onClick={() => {
                window.clearTimeout(searchTimer.current)
                setSearch('')
                update(Object.fromEntries(FILTER_KEYS.map((k) => [k, ''])))
              }}
            >
              <RotateCcw className="size-3.5" />
              초기화
            </Button>
          )}
        </div>

        {result.isError ? (
          <ErrorState error={result.error} />
        ) : result.isPending ? (
          <div className="space-y-2 p-4">
            {Array.from({ length: 8 }, (_, i) => (
              <Skeleton key={i} className="h-12" />
            ))}
          </div>
        ) : result.data.items.length === 0 ? (
          <EmptyState title="조건에 맞는 공고가 없습니다">필터를 줄이거나 상단에서 ‘전체’를 선택해 보세요.</EmptyState>
        ) : (
          <div className={cx('transition-opacity', result.isPlaceholderData && 'opacity-60')}>
            <table className="w-full text-sm">
              <thead className="hidden border-b border-line text-left text-xs text-ink-2 md:table-header-group">
                <tr>
                  <th className="px-5 py-2.5 font-medium">제목</th>
                  <th className="w-56 px-3 py-2.5 font-medium">기관</th>
                  <th className="w-28 px-3 py-2.5 font-medium">게시일</th>
                  <th className="w-24 px-5 py-2.5 text-right font-medium">마감</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {result.data.items.map((a) => (
                  <tr key={a.id} className="group block px-5 py-3 hover:bg-surface-2 md:table-row md:p-0">
                    <td className="block md:table-cell md:px-5 md:py-3">
                      <div className="flex items-start gap-2">
                        <a
                          href={a.url}
                          target="_blank"
                          rel="noreferrer"
                          className="min-w-0 flex-1 leading-5 text-ink group-hover:text-accent-ink hover:underline"
                        >
                          {a.title}
                          <ExternalLink className="ml-1 inline size-3 align-[-1px] text-ink-3" aria-label="원문 새 창" />
                        </a>
                      </div>
                      <div className="mt-1 flex flex-wrap gap-1">
                        {a.is_new && <Badge tone="accent">NEW</Badge>}
                        {kind !== 'support' && <KindBadge kind={a.kind} reason={a.kind_reason} />}
                        {a.apply_start && a.apply_end && (
                          <Badge className="tabular">
                            접수 {fmtDay(a.apply_start)} ~ {fmtDay(a.apply_end)}
                          </Badge>
                        )}
                      </div>
                    </td>
                    <td className="block pt-1 text-xs text-ink-2 md:table-cell md:px-3 md:py-3 md:text-sm">
                      <div className="truncate text-ink md:max-w-56">{a.org_name}</div>
                      <div className="truncate text-xs text-ink-2">
                        {a.category} · {a.region}
                        {a.board_name ? ` · ${a.board_name}` : ''}
                      </div>
                    </td>
                    <td className="tabular inline-block pt-1 pr-3 text-xs text-ink-2 md:table-cell md:px-3 md:py-3 md:text-sm">
                      {a.posted_on ? fmtDay(a.posted_on) : <span className="text-ink-3" title="목록에 게시일이 표시되지 않음">–</span>}
                    </td>
                    <td className="inline-block pt-1 md:table-cell md:px-5 md:py-3 md:text-right">
                      <DeadlineChip applyEnd={a.apply_end} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <div className="border-t border-line">
              <Pagination
                page={page}
                size={PAGE_SIZE}
                total={result.data.total}
                onChange={(p) => {
                  update({ page: String(p) })
                  window.scrollTo({ top: 0, behavior: 'smooth' })
                }}
              />
            </div>
          </div>
        )}
      </Card>
    </>
  )
}
