import { fmtNumber } from '../lib/format'
import { cx } from '../lib/cx'

export interface BarListItem {
  key: string
  label: string
  value: number
}

/** 순위형 가로 막대. 막대 끝에 값, 끝 4px 라운드·기준선 쪽은 직각. */
export function BarList({
  items,
  onSelect,
  selected,
  unit = '건',
  labelWidth = 'w-16',
}: {
  items: BarListItem[]
  onSelect?: (key: string) => void
  selected?: string
  unit?: string
  labelWidth?: string
}) {
  const max = Math.max(1, ...items.map((i) => i.value))
  return (
    <ul className="flex flex-col gap-1" aria-label="막대 목록">
      {items.map((item) => {
        const pct = (item.value / max) * 100
        const Tag = onSelect ? 'button' : 'div'
        return (
          <li key={item.key}>
            <Tag
              {...(onSelect ? { type: 'button' as const, onClick: () => onSelect(item.key) } : {})}
              title={`${item.label}: ${fmtNumber(item.value)}${unit}`}
              className={cx(
                'flex w-full items-center gap-3 rounded-md px-1 py-1 text-left',
                onSelect && 'hover:bg-surface-2',
                selected === item.key && 'bg-surface-2',
              )}
            >
              <span className={cx('shrink-0 truncate text-xs text-ink-2', labelWidth)}>{item.label}</span>
              <span className="flex min-w-0 flex-1 items-center gap-2">
                <span
                  className="h-3 rounded-r-[4px] bg-[var(--series-1)]"
                  style={{ width: `max(2px, calc(${pct}% - 3.5rem))` }}
                />
                <span className="tabular shrink-0 text-xs text-ink">{fmtNumber(item.value)}</span>
              </span>
            </Tag>
          </li>
        )
      })}
    </ul>
  )
}
