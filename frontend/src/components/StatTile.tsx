import type { LucideIcon } from 'lucide-react'
import type { ReactNode } from 'react'

import { Card, Skeleton } from './ui'

export function StatTile({
  label,
  value,
  icon: Icon,
  hint,
  loading,
}: {
  label: string
  value: ReactNode
  icon: LucideIcon
  hint?: ReactNode
  loading?: boolean
}) {
  return (
    <Card className="px-5 py-4">
      <div className="flex items-center gap-2 text-[13px] text-ink-2">
        <Icon className="size-4 text-ink-3" aria-hidden />
        {label}
      </div>
      {loading ? (
        <Skeleton className="mt-2 h-8 w-24" />
      ) : (
        <div className="mt-1.5 text-[28px] leading-9 font-semibold tracking-tight text-ink">{value}</div>
      )}
      {hint && <div className="mt-1 truncate text-xs text-ink-2">{hint}</div>}
    </Card>
  )
}
