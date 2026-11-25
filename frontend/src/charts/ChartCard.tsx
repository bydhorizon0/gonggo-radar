import { BarChart3, Table2 } from 'lucide-react'
import { useState, type ReactNode } from 'react'

import { Card, CardHeader } from '../components/ui'
import { cx } from '../lib/cx'

export interface TableColumn {
  key: string
  label: string
  numeric?: boolean
}

/** 차트 카드. 접근성을 위해 같은 데이터를 표로도 볼 수 있다. */
export function ChartCard({
  title,
  subtitle,
  columns,
  rows,
  children,
  className,
}: {
  title: string
  subtitle?: ReactNode
  columns: TableColumn[]
  rows: Record<string, ReactNode>[]
  children: ReactNode
  className?: string
}) {
  const [asTable, setAsTable] = useState(false)
  return (
    <Card className={cx('flex flex-col', className)}>
      <CardHeader
        title={title}
        subtitle={subtitle}
        action={
          <button
            type="button"
            onClick={() => setAsTable((v) => !v)}
            aria-pressed={asTable}
            className="inline-flex h-7 items-center gap-1 rounded-md px-2 text-xs text-ink-2 hover:bg-surface-2 hover:text-ink"
          >
            {asTable ? <BarChart3 className="size-3.5" /> : <Table2 className="size-3.5" />}
            {asTable ? '차트' : '표'}
          </button>
        }
      />
      <div className="min-h-0 flex-1 px-5 pb-4">
        {asTable ? (
          <div className="max-h-72 overflow-auto">
            <table className="w-full text-sm">
              <thead className="sticky top-0 bg-surface text-xs text-ink-2">
                <tr>
                  {columns.map((c) => (
                    <th key={c.key} className={cx('py-1.5 font-medium', c.numeric ? 'text-right' : 'text-left')}>
                      {c.label}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((r, i) => (
                  <tr key={i} className="border-t border-line">
                    {columns.map((c) => (
                      <td key={c.key} className={cx('py-1.5', c.numeric ? 'tabular text-right' : 'text-left')}>
                        {r[c.key]}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          children
        )}
      </div>
    </Card>
  )
}
