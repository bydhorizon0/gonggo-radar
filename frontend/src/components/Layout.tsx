import {
  Activity,
  LayoutDashboard,
  ListChecks,
  Loader2,
  Monitor,
  Moon,
  Newspaper,
  Play,
  Radar,
  Server,
  Sun,
} from 'lucide-react'
import { useState } from 'react'
import { Link, NavLink, Outlet } from 'react-router'

import type { Kind } from '../api/client'
import { isActiveRun, useRuns } from '../api/queries'
import { fmtNumber, fmtRelative } from '../lib/format'
import { KIND_LABEL, useKind } from '../lib/useKind'
import { RunNowDialog } from './RunNowDialog'
import { Button } from './ui'
import { cx } from '../lib/cx'

const NAV = [
  { to: '/', label: '개요', icon: LayoutDashboard, end: true },
  { to: '/announcements', label: '공고 탐색', icon: Newspaper },
  { to: '/sources', label: '사이트 상태', icon: Server },
  { to: '/runs', label: '수집 실행', icon: ListChecks },
]

type Theme = 'system' | 'light' | 'dark'
const THEME_ORDER: Theme[] = ['system', 'light', 'dark']
const THEME_ICON = { system: Monitor, light: Sun, dark: Moon }
const THEME_LABEL = { system: '시스템 테마', light: '라이트 테마', dark: '다크 테마' }

function readTheme(): Theme {
  try {
    const t = localStorage.getItem('theme')
    return t === 'light' || t === 'dark' ? t : 'system'
  } catch {
    return 'system'
  }
}

function ThemeToggle() {
  const [theme, setTheme] = useState<Theme>(readTheme)
  const Icon = THEME_ICON[theme]
  const next = () => {
    const t = THEME_ORDER[(THEME_ORDER.indexOf(theme) + 1) % THEME_ORDER.length]
    setTheme(t)
    try {
      if (t === 'system') localStorage.removeItem('theme')
      else localStorage.setItem('theme', t)
    } catch {
      /* 무시 */
    }
    if (t === 'system') delete document.documentElement.dataset.theme
    else document.documentElement.dataset.theme = t
  }
  return (
    <Button variant="ghost" size="sm" onClick={next} aria-label={`${THEME_LABEL[theme]} (클릭하여 변경)`} title={THEME_LABEL[theme]}>
      <Icon className="size-4" />
    </Button>
  )
}

function KindToggle() {
  const [kind, setKind] = useKind()
  return (
    <div role="radiogroup" aria-label="공고 종류" className="inline-flex rounded-lg border border-line bg-surface-2 p-0.5">
      {(['support', 'all', 'general'] as Kind[]).map((k) => (
        <button
          key={k}
          type="button"
          role="radio"
          aria-checked={kind === k}
          onClick={() => setKind(k)}
          className={cx(
            'h-7 rounded-md px-2.5 text-xs font-medium transition-colors',
            kind === k ? 'bg-surface text-ink shadow-sm' : 'text-ink-2 hover:text-ink',
          )}
        >
          {k === 'support' ? '지원사업만' : KIND_LABEL[k]}
        </button>
      ))}
    </div>
  )
}

function RunStatusPill() {
  const runs = useRuns(5)
  const [open, setOpen] = useState(false)
  const latest = runs.data?.[0]
  const active = latest && isActiveRun(latest.status) ? latest : null

  return (
    <>
      {active ? (
        <Link
          to={`/runs/${active.id}`}
          className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-accent-soft px-2.5 text-xs font-medium text-accent-ink"
        >
          <Loader2 className="size-3.5 animate-spin" />
          {active.status === 'queued'
            ? '수집 대기 중'
            : `수집 중 ${fmtNumber(active.done_sources)}/${fmtNumber(active.total_sources)}`}
        </Link>
      ) : (
        <>
          {latest?.finished_at && (
            <span className="hidden text-xs text-ink-2 md:inline" title="마지막 수집 완료 시각">
              <Activity className="mr-1 inline size-3.5 align-[-2px]" />
              {fmtRelative(latest.finished_at)} 수집
            </span>
          )}
          <Button variant="primary" size="sm" onClick={() => setOpen(true)}>
            <Play className="size-3.5" />
            지금 수집
          </Button>
        </>
      )}
      <RunNowDialog open={open} onClose={() => setOpen(false)} />
    </>
  )
}

export function Layout() {
  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[220px_1fr]">
      <div className="border-b border-line bg-surface lg:border-r lg:border-b-0">
      <aside className="lg:sticky lg:top-0 lg:h-dvh">
        <div className="flex h-14 items-center gap-2 px-4 lg:h-16 lg:px-5">
          <span className="grid size-8 place-items-center rounded-lg bg-accent text-white">
            <Radar className="size-4.5" />
          </span>
          <div className="leading-tight">
            <div className="text-[15px] font-bold tracking-tight">공고 레이더</div>
            <div className="text-[11px] text-ink-2">지원사업 수집 대시보드</div>
          </div>
        </div>
        <nav className="flex gap-1 overflow-x-auto px-3 pb-2 lg:flex-col lg:px-3 lg:pt-2" aria-label="주요 메뉴">
          {NAV.map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) =>
                cx(
                  'flex h-9 shrink-0 items-center gap-2.5 rounded-lg px-3 text-sm whitespace-nowrap transition-colors',
                  isActive ? 'bg-accent-soft font-semibold text-accent-ink' : 'text-ink-2 hover:bg-surface-2 hover:text-ink',
                )
              }
            >
              <Icon className="size-4" />
              {label}
            </NavLink>
          ))}
        </nav>
      </aside>
      </div>
      <div className="min-w-0">
        <header className="sticky top-0 z-10 flex h-14 items-center justify-between gap-3 border-b border-line bg-bg/85 px-4 backdrop-blur sm:px-6">
          <KindToggle />
          <div className="flex items-center gap-2">
            <RunStatusPill />
            <ThemeToggle />
          </div>
        </header>
        <main className="mx-auto w-full max-w-[1400px] px-4 py-6 sm:px-6">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
