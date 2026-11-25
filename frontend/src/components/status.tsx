import type { ResultStatus, RunStatus, SourceHealth } from '../api/client'
import { HEALTH_META, RUN_META, type StatusMeta } from './statusMeta'
import { Badge } from './ui'
import { cx } from '../lib/cx'

export function StatusBadge({ meta, spin }: { meta: StatusMeta; spin?: boolean }) {
  const Icon = meta.icon
  return (
    <Badge tone={meta.tone} title={meta.description}>
      <Icon className={cx('size-3.5', spin && 'animate-spin')} aria-hidden />
      {meta.label}
    </Badge>
  )
}

export function HealthBadge({ health }: { health: SourceHealth }) {
  return <StatusBadge meta={HEALTH_META[health]} />
}

export function ResultBadge({ status }: { status: ResultStatus }) {
  return <StatusBadge meta={HEALTH_META[status]} />
}

export function RunBadge({ status }: { status: RunStatus }) {
  return <StatusBadge meta={RUN_META[status]} spin={status === 'running'} />
}

const DOT: Record<ResultStatus, string> = {
  ok: 'bg-good',
  empty: 'bg-warning',
  error: 'bg-critical',
}

/** 최근 수집 결과를 오래된 것 → 최신 순으로 작은 막대로 보여준다. */
export function HistoryDots({ history, size = 10 }: { history: ResultStatus[]; size?: number }) {
  const padded: (ResultStatus | null)[] = [
    ...Array<null>(Math.max(0, size - history.length)).fill(null),
    ...history.slice(-size),
  ]
  const summary = history.length
    ? `최근 ${history.length}회: ` + history.map((h) => HEALTH_META[h].label).join(', ')
    : '수집 이력 없음'
  return (
    <span className="inline-flex items-center gap-[2px]" role="img" aria-label={summary} title={summary}>
      {padded.map((s, i) => (
        <span key={i} className={cx('h-3.5 w-1.5 rounded-[2px]', s ? DOT[s] : 'bg-neutral-soft')} />
      ))}
    </span>
  )
}
