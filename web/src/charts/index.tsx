import { useState } from 'react'
import { Area, Bar, BarChart, CartesianGrid, ComposedChart, Legend, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { SeriesPoint, TimeSeries } from '../api/types'
import { bucketLabel, formatDate, formatNumber } from '../lib/format'

type NumericKey = Exclude<keyof SeriesPoint, 'bucket_start'>
/** `slot` is the fixed palette slot of the entity, so a color never changes its meaning. */
export interface Series { key: NumericKey; name: string; slot: 1 | 2 | 3 }

interface Props { title: string; note?: string; data: TimeSeries; series: Series[]; unit?: string; form: 'line' | 'bar' }

const ink = 'var(--ink-2)'

/** One chart on one axis, with a tooltip and a table view of the same numbers. */
export function SeriesChart({ title, note, data, series, unit = '', form }: Props) {
  const [table, setTable] = useState(false)
  const points = data.points
  const empty = !points.some((p) => series.some((s) => p[s.key]))
  const tick = (iso: string) => bucketLabel(iso, data.bucket_seconds)
  const common = { data: points, margin: { top: 8, right: 12, bottom: 0, left: 0 } }
  const axes = [
    <CartesianGrid key="grid" vertical={false} stroke="var(--grid)" />,
    <XAxis key="x" dataKey="bucket_start" tickFormatter={tick} minTickGap={36} tickLine={false} axisLine={{ stroke: 'var(--axis)' }} tick={{ fill: ink, fontSize: 12 }} />,
    <YAxis key="y" width={46} tickLine={false} axisLine={false} tick={{ fill: ink, fontSize: 12 }} allowDecimals={form === 'line'}
      domain={form === 'line' && series.some((s) => s.key.includes('temperature')) ? ['auto', 'auto'] : [0, 'auto']} />,
    <Tooltip key="tip" cursor={{ fill: 'var(--hover)', stroke: 'var(--axis)' }} labelFormatter={(iso) => formatDate(String(iso))}
      formatter={(value) => formatNumber(value as number, 1, unit)}
      contentStyle={{ background: 'var(--surface)', border: '1px solid var(--line)', borderRadius: 6, color: 'var(--ink)' }}
      itemStyle={{ color: 'var(--ink)' }} />,
    series.length > 1 && <Legend key="legend" iconSize={10} formatter={(text) => <span style={{ color: ink }}>{text}</span>} />,
  ]
  return (
    <section className="card chart" aria-label={title}>
      <div className="chart-head">
        <div><h2>{title}{unit && <small>, {unit}</small>}</h2>{note && <p className="note">{note}</p>}</div>
        <button className="link" onClick={() => setTable(!table)}>{table ? 'Chart' : 'Table'}</button>
      </div>
      {empty ? <p className="empty">No data for the selected period.</p> : table ? (
        <div className="table-wrap chart-table">
          <table>
            <thead><tr><th>Interval start</th>{series.map((s) => <th key={s.key} className="num">{s.name}</th>)}</tr></thead>
            <tbody>
              {points.filter((p) => series.some((s) => p[s.key])).map((p) => (
                <tr key={p.bucket_start}><td>{formatDate(p.bucket_start)}</td>{series.map((s) => <td key={s.key} className="num">{formatNumber(p[s.key])}</td>)}</tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <ResponsiveContainer width="100%" height={240}>
          {form === 'bar' ? (
            <BarChart {...common} barGap={2}>
              {axes}
              {series.map((s) => <Bar key={s.key} dataKey={s.key} name={s.name} fill={`var(--series-${s.slot})`} maxBarSize={24} radius={[4, 4, 0, 0]} isAnimationActive={false} />)}
            </BarChart>
          ) : (
            <ComposedChart {...common}>
              {axes}
              {/* A fill is honest only when the axis starts at zero. */}
              {series.length === 1 && !series[0].key.includes('temperature') && <Area dataKey={series[0].key} name={series[0].name} stroke="none" fill={`var(--series-${series[0].slot})`} fillOpacity={0.1} isAnimationActive={false} tooltipType="none" legendType="none" />}
              {/* Gaps are left open: missing data must not look like a measured line. */}
              {series.map((s) => <Line key={s.key} dataKey={s.key} name={s.name} stroke={`var(--series-${s.slot})`} strokeWidth={2} dot={{ r: 2, strokeWidth: 0, fill: `var(--series-${s.slot})` }} activeDot={{ r: 5 }} isAnimationActive={false} />)}
            </ComposedChart>
          )}
        </ResponsiveContainer>
      )}
    </section>
  )
}
