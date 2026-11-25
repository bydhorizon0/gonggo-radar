const numberFmt = new Intl.NumberFormat('ko-KR')
const compactFmt = new Intl.NumberFormat('ko-KR', { notation: 'compact', maximumFractionDigits: 1 })
const percentFmt = new Intl.NumberFormat('ko-KR', { style: 'percent', maximumFractionDigits: 0 })
const relativeFmt = new Intl.RelativeTimeFormat('ko', { numeric: 'auto' })
const dateTimeFmt = new Intl.DateTimeFormat('ko-KR', {
  month: 'numeric',
  day: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
  hour12: false,
})

export const fmtNumber = (n: number) => numberFmt.format(n)
export const fmtCompact = (n: number) => (n < 10_000 ? numberFmt.format(n) : compactFmt.format(n))
export const fmtPercent = (ratio: number | null | undefined) =>
  ratio === null || ratio === undefined ? '–' : percentFmt.format(ratio)

/** 'YYYY-MM-DD' 문자열을 로컬 날짜로 해석한다(UTC 해석으로 하루 밀리는 문제 방지). */
export function parseDay(day: string): Date {
  const [y, m, d] = day.split('-').map(Number)
  return new Date(y, m - 1, d)
}

export function todayLocal(): Date {
  const now = new Date()
  return new Date(now.getFullYear(), now.getMonth(), now.getDate())
}

export const fmtDay = (day: string | null | undefined) => (day ? day.replaceAll('-', '.') : '–')
export const fmtShortDay = (day: string) => {
  const d = parseDay(day)
  return `${d.getMonth() + 1}/${d.getDate()}`
}

export const fmtDateTime = (iso: string | null | undefined) =>
  iso ? dateTimeFmt.format(new Date(iso)) : '–'

export function fmtRelative(iso: string | null | undefined): string {
  if (!iso) return '–'
  const diffSec = (new Date(iso).getTime() - Date.now()) / 1000
  const abs = Math.abs(diffSec)
  if (abs < 60) return '방금'
  if (abs < 3600) return relativeFmt.format(Math.round(diffSec / 60), 'minute')
  if (abs < 86_400) return relativeFmt.format(Math.round(diffSec / 3600), 'hour')
  return relativeFmt.format(Math.round(diffSec / 86_400), 'day')
}

export function fmtDuration(sec: number | null | undefined): string {
  if (sec === null || sec === undefined) return '–'
  if (sec < 60) return `${Math.round(sec)}초`
  const m = Math.floor(sec / 60)
  const s = Math.round(sec % 60)
  return s ? `${m}분 ${s}초` : `${m}분`
}

/** 마감일까지 남은 일수. 지났으면 음수. */
export function daysUntil(day: string): number {
  return Math.round((parseDay(day).getTime() - todayLocal().getTime()) / 86_400_000)
}
