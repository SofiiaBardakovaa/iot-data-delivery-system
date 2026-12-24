import { useState } from 'react'
import { api } from '../api/client'
import type { LlmAnalysis, Page, TimeSeries } from '../api/types'
import { useAuth } from '../auth'
import { SeriesChart } from '../charts'
import { formatDate, formatDuration, formatNumber, label } from '../lib/format'
import { Badge, Card, DeviceSelect, PageHeader, PERIODS, periodStart, QueryState, Select, Tile, useAction, useApi, useDevices } from '../ui'

const range = (min: number | null, max: number | null, unit: string) => `from ${formatNumber(min, 2)} to ${formatNumber(max, 2)} ${unit}`

export function AnalyticsPage() {
  const { can } = useAuth()
  const [hours, setHours] = useState('24')
  const [device, setDevice] = useState('')
  const series = useApi<TimeSeries>('/dashboard/timeseries', { period_from: periodStart(hours), device_id: device })
  const s = series.data?.summary
  return (
    <>
      <PageHeader title="Analytics" hint="Readings, retransmissions and delays for the selected period." />
      <div className="filters">
        <Select label="Period" value={hours} onChange={setHours} options={PERIODS} all={null} />
        <DeviceSelect value={device} onChange={setDevice} />
      </div>
      <QueryState query={series}>
        {series.data && s && (
          <div className={series.isPlaceholderData ? 'stale' : ''}>
            <div className="tiles">
              <Tile label="Messages" value={formatNumber(s.messages)} note={`${s.acknowledged} with ACK`} />
              <Tile label="Average temperature" value={formatNumber(s.average_temperature, 2, '°C')} note={range(s.min_temperature, s.max_temperature, '°C')} />
              <Tile label="Average light level" value={formatNumber(s.average_light_level, 2, 'lx')} note={range(s.min_light_level, s.max_light_level, 'lx')} />
              <Tile label="Average delivery delay" value={formatDuration(s.average_delay_seconds)} note={`maximum ${formatDuration(s.max_delay_seconds)}`} />
            </div>
            <SeriesChart title="Measured on the device and received by the server" form="bar" data={series.data}
              note="During an outage “Measured” keeps growing while “Received” stays at zero. After recovery the server receives the buffered queue."
              series={[{ key: 'collected', name: 'Measured', slot: 1 }, { key: 'received', name: 'Received', slot: 2 }]} />
            <div className="grid2">
              <SeriesChart title="Repeated and rejected attempts" form="bar" data={series.data}
                series={[{ key: 'duplicate_attempts', name: 'Duplicates', slot: 2 }, { key: 'failed_attempts', name: 'Rejected', slot: 3 }]} />
              <SeriesChart title="Delivery delay" unit="s" form="line" data={series.data}
                series={[{ key: 'average_delay_seconds', name: 'Average delay', slot: 3 }]} />
              <SeriesChart title="Temperature" unit="°C" form="line" data={series.data} series={[{ key: 'average_temperature', name: 'Average temperature', slot: 1 }]} />
              <SeriesChart title="Light level" unit="lx" form="line" data={series.data} series={[{ key: 'average_light_level', name: 'Average light level', slot: 2 }]} />
            </div>
          </div>
        )}
      </QueryState>
      {can('explainDelays') && <Explanations />}
    </>
  )
}

function Explanations() {
  const { uidOf } = useDevices()
  const [device, setDevice] = useState('')
  const [hours, setHours] = useState('24')
  const history = useApi<Page<LlmAnalysis>>('/analytics/delay-explanations', { limit: 5, device_id: device })
  const explain = useAction(() => api.post('/analytics/delay-explanations', {
    device_id: device, period_from: periodStart(hours), period_to: new Date().toISOString(),
  }), 'Request processed.')
  return (
    <Card title="Delay explanations (LLM)"
      note="The language model suggests possible causes based on the logs. This is advice, not a confirmed diagnosis. Without a configured provider the rest of the system works as usual.">
      <div className="filters">
        <DeviceSelect value={device} onChange={setDevice} all="Select a device" />
        <Select label="Period" value={hours} onChange={setHours} options={PERIODS} all={null} />
        <button className="primary" disabled={!device || explain.isPending} onClick={() => explain.mutate(undefined)}>
          {explain.isPending ? 'Analyzing…' : 'Explain delays'}
        </button>
      </div>
      <QueryState query={history}>
        {history.data?.items.length === 0 && <p className="empty">No saved explanations.</p>}
        {history.data?.items.map((a, index) => (
          <details key={a.id} className="analysis" open={index === 0}>
            <summary>{uidOf(a.device_id)}, {formatDate(a.created_at)} <Badge code={a.status} /></summary>
            <p className="note">Period: {formatDate(a.period_start)} – {formatDate(a.period_end)}. Model: {a.model_name || 'not configured'}.</p>
            {a.error_message && <div className="error-box">{a.error_message}</div>}
            {a.result && (
              <>
                <p>{a.result.summary}</p>
                {a.result.possible_causes.length > 0 && <h3>Possible causes</h3>}
                <ul>{a.result.possible_causes.map((c) => (
                  <li key={c.cause}><strong>{c.cause}</strong> (confidence: {label(c.confidence).toLowerCase()}). {c.explanation}
                    {c.supporting_evidence.length > 0 && <ul>{c.supporting_evidence.map((e) => <li key={e}>{e}</li>)}</ul>}
                  </li>
                ))}</ul>
                {a.result.recommendations.length > 0 && <><h3>Recommendations</h3><ul>{a.result.recommendations.map((r) => <li key={r}>{r}</li>)}</ul></>}
                {a.result.limitations.length > 0 && <><h3>Limitations</h3><ul>{a.result.limitations.map((r) => <li key={r}>{r}</li>)}</ul></>}
              </>
            )}
          </details>
        ))}
      </QueryState>
    </Card>
  )
}
