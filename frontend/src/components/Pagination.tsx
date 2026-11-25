import { ChevronLeft, ChevronRight } from 'lucide-react'

import { fmtNumber } from '../lib/format'
import { Button } from './ui'

export function Pagination({
  page,
  size,
  total,
  onChange,
}: {
  page: number
  size: number
  total: number
  onChange: (page: number) => void
}) {
  const pages = Math.max(1, Math.ceil(total / size))
  const from = total === 0 ? 0 : (page - 1) * size + 1
  const to = Math.min(total, page * size)
  return (
    <nav className="flex items-center justify-between gap-3 px-5 py-3 text-xs text-ink-2" aria-label="페이지">
      <span className="tabular">
        {fmtNumber(from)}–{fmtNumber(to)} / {fmtNumber(total)}건
      </span>
      <div className="flex items-center gap-1">
        <Button size="sm" variant="ghost" disabled={page <= 1} onClick={() => onChange(page - 1)} aria-label="이전 페이지">
          <ChevronLeft className="size-4" />
        </Button>
        <span className="tabular min-w-16 text-center">
          {page} / {pages}
        </span>
        <Button size="sm" variant="ghost" disabled={page >= pages} onClick={() => onChange(page + 1)} aria-label="다음 페이지">
          <ChevronRight className="size-4" />
        </Button>
      </div>
    </nav>
  )
}
