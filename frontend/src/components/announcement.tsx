import { ExternalLink } from 'lucide-react'

import type { Announcement } from '../api/client'
import { daysUntil, fmtDay } from '../lib/format'
import { Badge } from './ui'
import { cx } from '../lib/cx'

export function KindBadge({ kind, reason }: { kind: Announcement['kind']; reason?: string | null }) {
  const why = reason ? `분류 근거: '${reason}'` : '키워드 없음 → 게시판 성격으로 분류'
  return kind === 'support' ? (
    <Badge tone="accent" title={why}>
      지원사업
    </Badge>
  ) : (
    <Badge tone="neutral" title={why}>
      일반공고
    </Badge>
  )
}

export function DeadlineChip({ applyEnd }: { applyEnd: string | null | undefined }) {
  if (!applyEnd) return <span className="text-xs text-ink-3">–</span>
  const d = daysUntil(applyEnd)
  if (d < 0)
    return (
      <span className="text-xs text-ink-3" title={`마감 ${fmtDay(applyEnd)}`}>
        마감
      </span>
    )
  const tone = d <= 3 ? 'critical' : d <= 7 ? 'warning' : 'neutral'
  return (
    <Badge tone={tone} title={`마감 ${fmtDay(applyEnd)}`} className="tabular">
      {d === 0 ? 'D-day' : `D-${d}`}
    </Badge>
  )
}

/** 공고 한 줄: 제목(원문 링크) + 기관 정보 + 날짜. 개요/상세 패널에서 쓴다. */
export function AnnouncementLine({ item, showDeadline }: { item: Announcement; showDeadline?: boolean }) {
  return (
    <li className="group flex items-start gap-3 px-5 py-2.5 hover:bg-surface-2">
      <div className="min-w-0 flex-1">
        <a
          href={item.url}
          target="_blank"
          rel="noreferrer"
          className="line-clamp-2 text-sm leading-5 text-ink group-hover:text-accent-ink hover:underline"
        >
          {item.title}
          <ExternalLink className="ml-1 inline size-3 align-[-1px] text-ink-3" aria-label="원문 새 창" />
        </a>
        <div className="mt-0.5 flex flex-wrap items-center gap-x-2 text-xs text-ink-2">
          <span className="truncate">{item.org_name}</span>
          <span className="text-ink-3">·</span>
          <span>{item.region}</span>
          {item.posted_on && (
            <>
              <span className="text-ink-3">·</span>
              <span className="tabular">{fmtDay(item.posted_on)}</span>
            </>
          )}
        </div>
      </div>
      <div className={cx('flex shrink-0 items-center gap-1.5 pt-0.5')}>
        {item.is_new && <Badge tone="accent">NEW</Badge>}
        {showDeadline && <DeadlineChip applyEnd={item.apply_end} />}
      </div>
    </li>
  )
}
