import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import {
  daysUntil,
  fmtCompact,
  fmtDay,
  fmtDuration,
  fmtPercent,
  fmtRelative,
  fmtShortDay,
  parseDay,
} from './format'

describe('날짜', () => {
  it("'YYYY-MM-DD'를 로컬 날짜로 해석한다 (UTC 해석으로 하루 밀리지 않음)", () => {
    const d = parseDay('2026-11-25')
    expect([d.getFullYear(), d.getMonth() + 1, d.getDate()]).toEqual([2026, 11, 25])
  })

  it('표시 형식', () => {
    expect(fmtDay('2026-11-05')).toBe('2026.11.05')
    expect(fmtDay(null)).toBe('–')
    expect(fmtShortDay('2026-01-09')).toBe('1/9')
  })
})

describe('D-day / 상대 시간', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    vi.setSystemTime(new Date(2026, 10, 25, 23, 30)) // 로컬 11/25 23:30
  })
  afterEach(() => vi.useRealTimers())

  it('마감까지 남은 일수는 시각과 무관하게 날짜 차이로 센다', () => {
    expect(daysUntil('2026-11-25')).toBe(0)
    expect(daysUntil('2026-11-26')).toBe(1)
    expect(daysUntil('2026-12-02')).toBe(7)
    expect(daysUntil('2026-11-24')).toBe(-1)
  })

  it('상대 시간', () => {
    const now = Date.now()
    expect(fmtRelative(new Date(now - 20_000).toISOString())).toBe('방금')
    expect(fmtRelative(new Date(now - 5 * 60_000).toISOString())).toBe('5분 전')
    expect(fmtRelative(new Date(now - 3 * 3_600_000).toISOString())).toBe('3시간 전')
    expect(fmtRelative(null)).toBe('–')
  })
})

describe('숫자', () => {
  it('1만 미만은 그대로, 이상은 축약', () => {
    expect(fmtCompact(9_582)).toBe('9,582')
    expect(fmtCompact(12_340)).toBe('1.2만')
  })

  it('비율과 소요 시간', () => {
    expect(fmtPercent(0.956)).toBe('96%')
    expect(fmtPercent(null)).toBe('–')
    expect(fmtDuration(42.4)).toBe('42초')
    expect(fmtDuration(276)).toBe('4분 36초')
    expect(fmtDuration(120)).toBe('2분')
    expect(fmtDuration(undefined)).toBe('–')
  })
})
