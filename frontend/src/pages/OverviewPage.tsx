import { CalendarClock, CalendarDays, Gauge, Sparkles } from 'lucide-react'
import { Link, useNavigate } from 'react-router'

import { useAnnouncements, useBreakdown, useClosingSoon, useOverview, useTimeline } from '../api/queries'
import { BarList } from '../charts/BarList'
import { ChartCard } from '../charts/ChartCard'
import { ColumnChart } from '../charts/ColumnChart'
import { AnnouncementLine } from '../components/announcement'
import { StatTile } from '../components/StatTile'
import { RunBadge } from '../components/status'
import { Card, CardHeader, EmptyState, ErrorState, PageHeader, Skeleton } from '../components/ui'
import { fmtDateTime, fmtDay, fmtDuration, fmtNumber, fmtPercent, fmtRelative, fmtShortDay, parseDay } from '../lib/format'
import { KIND_LABEL, useKind } from '../lib/useKind'

const WEEKDAY = ['일', '월', '화', '수', '목', '금', '토']

function DeadlineCard() {
  const [kind] = useKind()
  const closing = useClosingSoon(kind)
  const latest = useAnnouncements({ kind, page: 1, size: 8 })
  const useFallback = closing.isSuccess && closing.data.length === 0
  const items = useFallback ? latest.data?.items : closing.data

  return (
    <Card className="flex flex-col">
      <CardHeader
        title={useFallback ? '최신 공고' : '마감 임박'}
        subtitle={useFallback ? '7일 안에 마감되는 공고가 없어 최근 게시 공고를 보여줍니다' : '7일 안에 접수가 끝나는 공고'}
        action={
          <Link to={useFallback ? '/announcements' : '/announcements?sort=deadline&status=open'} className="text-xs text-accent-ink hover:underline">
            전체 보기
          </Link>
        }
      />
      {closing.isPending ? (
        <div className="space-y-3 px-5 pb-5">
          {Array.from({ length: 5 }, (_, i) => (
            <Skeleton key={i} className="h-9" />
          ))}
        </div>
      ) : closing.isError ? (
        <ErrorState error={closing.error} />
      ) : items && items.length ? (
        <ul className="divide-y divide-line pb-2">
          {items.map((a) => (
            <AnnouncementLine key={a.id} item={a} showDeadline />
          ))}
        </ul>
      ) : (
        <EmptyState title="표시할 공고가 없습니다" />
      )}
    </Card>
  )
}

function LastRunCard() {
  const [kind] = useKind()
  const overview = useOverview(kind)
  const run = overview.data?.last_run
  return (
    <Card className="flex flex-col">
      <CardHeader
        title="최근 수집"
        action={
          <Link to="/runs" className="text-xs text-accent-ink hover:underline">
            실행 이력
          </Link>
        }
      />
      {!run ? (
        <EmptyState title="아직 수집 이력이 없습니다">상단의 ‘지금 수집’으로 첫 수집을 시작하세요.</EmptyState>
      ) : (
        <div className="px-5 pb-5">
          <div className="flex items-center gap-2">
            <Link to={`/runs/${run.id}`} className="text-sm font-semibold hover:underline">
              #{run.id}
            </Link>
            <RunBadge status={run.status} />
            <span className="text-xs text-ink-2">{fmtRelative(run.finished_at)}</span>
          </div>
          <dl className="mt-4 grid grid-cols-2 gap-x-4 gap-y-3 text-sm">
            <div>
              <dt className="text-xs text-ink-2">대상 사이트</dt>
              <dd className="tabular font-medium">{fmtNumber(run.total_sources)}</dd>
            </div>
            <div>
              <dt className="text-xs text-ink-2">소요 시간</dt>
              <dd className="font-medium">{fmtDuration(run.duration_sec)}</dd>
            </div>
            <div>
              <dt className="text-xs text-ink-2">신규 공고</dt>
              <dd className="tabular font-medium">{fmtNumber(run.new_items)}</dd>
            </div>
            <div>
              <dt className="text-xs text-ink-2">완료 시각</dt>
              <dd className="font-medium">{fmtDateTime(run.finished_at)}</dd>
            </div>
          </dl>
          {/* 결과 구성: 정상/0건/오류 비율 (얇은 분할 막대 + 범례) */}
          <div className="mt-4">
            <div className="flex h-2 gap-[2px] overflow-hidden rounded-full" role="img" aria-label={`정상 ${run.ok_count}, 0건 ${run.empty_count}, 오류 ${run.error_count}`}>
              {[
                { n: run.ok_count, c: 'bg-good' },
                { n: run.empty_count, c: 'bg-warning' },
                { n: run.error_count, c: 'bg-critical' },
              ]
                .filter((s) => s.n > 0)
                .map((s, i) => (
                  <span key={i} className={s.c} style={{ flexGrow: s.n }} />
                ))}
            </div>
            <ul className="mt-2 flex gap-3 text-xs text-ink-2">
              <li className="flex items-center gap-1">
                <span className="size-2 rounded-full bg-good" />
                정상 {fmtNumber(run.ok_count)}
              </li>
              <li className="flex items-center gap-1">
                <span className="size-2 rounded-full bg-warning" />
                0건 {fmtNumber(run.empty_count)}
              </li>
              <li className="flex items-center gap-1">
                <span className="size-2 rounded-full bg-critical" />
                오류 {fmtNumber(run.error_count)}
              </li>
            </ul>
          </div>
        </div>
      )}
    </Card>
  )
}

export function OverviewPage() {
  const [kind] = useKind()
  const navigate = useNavigate()
  const overview = useOverview(kind)
  const timeline = useTimeline(kind, 30)
  const regions = useBreakdown('region', kind)
  const categories = useBreakdown('category', kind)
  const o = overview.data
  const label = KIND_LABEL[kind]

  const timelineData =
    timeline.data?.map((p) => {
      const d = parseDay(p.date)
      return {
        key: p.date,
        label: fmtShortDay(p.date),
        value: p.count,
        tooltipLabel: `${fmtDay(p.date)} (${WEEKDAY[d.getDay()]})`,
      }
    }) ?? []
  const last7 = timelineData.slice(-7).reduce((s, d) => s + d.value, 0)

  return (
    <>
      <PageHeader
        title="개요"
        description={
          o?.last_crawled_at
            ? `${fmtNumber(o.sources_enabled)}개 게시판 수집 중 · 마지막 수집 ${fmtRelative(o.last_crawled_at)}`
            : '공공기관 지원사업 공고 수집 현황'
        }
      />
      {overview.isError ? (
        <Card>
          <ErrorState error={overview.error} />
        </Card>
      ) : (
        <div className="grid grid-cols-2 gap-3 xl:grid-cols-4">
          <StatTile
            label={`오늘 게시된 ${label}`}
            icon={Sparkles}
            loading={overview.isPending}
            value={o && fmtNumber(o.new_today)}
            hint={o && `누적 ${fmtNumber(o.total)}건`}
          />
          <StatTile
            label="최근 7일"
            icon={CalendarDays}
            loading={overview.isPending}
            value={o && fmtNumber(o.new_7d)}
            hint={timeline.data ? `하루 평균 ${fmtNumber(Math.round(last7 / 7))}건` : undefined}
          />
          <StatTile
            label="접수 중"
            icon={CalendarClock}
            loading={overview.isPending}
            value={o && fmtNumber(o.open_now)}
            hint="마감일이 남은 공고 (목록에 기간이 표시된 경우)"
          />
          <StatTile
            label="정상 수집 사이트"
            icon={Gauge}
            loading={overview.isPending}
            value={o && o.sources_enabled ? fmtPercent(o.sources_ok / o.sources_enabled) : '–'}
            hint={
              o && (
                <Link to="/sources" className="hover:underline">
                  활성 {fmtNumber(o.sources_enabled)}개 중 {fmtNumber(o.sources_ok)}개 정상 →
                </Link>
              )
            }
          />
        </div>
      )}

      <div className="mt-3 grid gap-3 xl:grid-cols-3">
        <ChartCard
          className="xl:col-span-2"
          title={`일별 게시 ${label}`}
          subtitle="최근 30일 · 목록의 게시일 기준 · 게시판마다 최근 몇 페이지만 수집하므로 오래된 날짜는 일부만 반영"
          columns={[
            { key: 'date', label: '날짜' },
            { key: 'count', label: '공고 수', numeric: true },
          ]}
          rows={timelineData.map((d) => ({ date: d.tooltipLabel, count: fmtNumber(d.value) }))}
        >
          {timeline.isPending ? (
            <Skeleton className="h-[240px]" />
          ) : (
            <ColumnChart data={timelineData} height={240} ariaLabel={`최근 30일 일별 ${label} 게시 건수`} />
          )}
        </ChartCard>
        <ChartCard
          title="지역별"
          subtitle="막대를 누르면 해당 지역 공고로 이동"
          columns={[
            { key: 'region', label: '지역' },
            { key: 'count', label: '공고 수', numeric: true },
          ]}
          rows={(regions.data ?? []).map((r) => ({ region: r.key, count: fmtNumber(r.count) }))}
        >
          {regions.isPending ? (
            <Skeleton className="h-[240px]" />
          ) : (
            <div className="pr-1 xl:max-h-[260px] xl:overflow-y-auto">
              <BarList
                items={(regions.data ?? []).map((r) => ({ key: r.key, label: r.key, value: r.count }))}
                onSelect={(region) => void navigate(`/announcements?region=${encodeURIComponent(region)}`)}
                labelWidth="w-9"
              />
            </div>
          )}
        </ChartCard>
      </div>

      <div className="mt-3 grid gap-3 lg:grid-cols-2 xl:grid-cols-3">
        <DeadlineCard />
        <LastRunCard />
        <ChartCard
          title="기관 분류별"
          columns={[
            { key: 'category', label: '분류' },
            { key: 'count', label: '공고 수', numeric: true },
          ]}
          rows={(categories.data ?? []).map((r) => ({ category: r.key, count: fmtNumber(r.count) }))}
        >
          {categories.isPending ? (
            <Skeleton className="h-32" />
          ) : (
            <BarList
              items={(categories.data ?? []).map((r) => ({ key: r.key, label: r.key, value: r.count }))}
              onSelect={(c) => void navigate(`/announcements?category=${encodeURIComponent(c)}`)}
            />
          )}
        </ChartCard>
      </div>
    </>
  )
}
