import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

import { fmtNumber } from '../lib/format'

export interface ColumnDatum {
  key: string
  label: string
  value: number
  tooltipLabel?: string
}

interface TooltipPayload {
  payload: ColumnDatum
}

function ColumnTooltip({ active, payload, unit }: { active?: boolean; payload?: TooltipPayload[]; unit: string }) {
  if (!active || !payload?.length) return null
  const d = payload[0].payload
  return (
    <div className="rounded-lg border border-line bg-surface px-3 py-2 text-xs shadow-lg">
      <div className="text-ink-2">{d.tooltipLabel ?? d.label}</div>
      <div className="tabular mt-0.5 flex items-center gap-1.5 text-sm font-semibold text-ink">
        <span className="size-2 rounded-full bg-[var(--series-1)]" />
        {fmtNumber(d.value)}
        {unit}
      </div>
    </div>
  )
}

/** 단일 시리즈 세로 막대(일별 추이, 분포). 막대 끝 4px 라운드, 막대 폭 상한, 호버 툴팁. */
export function ColumnChart({
  data,
  height = 220,
  unit = '건',
  ariaLabel,
}: {
  data: ColumnDatum[]
  height?: number
  unit?: string
  ariaLabel: string
}) {
  return (
    <div role="img" aria-label={ariaLabel} style={{ height }}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 8, right: 4, bottom: 0, left: -12 }} barCategoryGap="20%">
          <CartesianGrid vertical={false} stroke="var(--grid)" />
          <XAxis
            dataKey="label"
            tickLine={false}
            axisLine={{ stroke: 'var(--axis)' }}
            tick={{ fill: 'var(--ink-2)', fontSize: 11 }}
            interval="preserveStartEnd"
            minTickGap={16}
          />
          <YAxis
            allowDecimals={false}
            tickLine={false}
            axisLine={false}
            width={44}
            tick={{ fill: 'var(--ink-2)', fontSize: 11 }}
            tickFormatter={(v: number) => fmtNumber(v)}
          />
          <Tooltip
            cursor={{ fill: 'var(--surface-2)' }}
            content={<ColumnTooltip unit={unit} />}
            isAnimationActive={false}
          />
          <Bar dataKey="value" fill="var(--series-1)" radius={[4, 4, 0, 0]} maxBarSize={18} isAnimationActive={false} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}
