import { useState } from 'react'
import { Link } from 'react-router-dom'
import type { AttemptRow, Connectivity, ConnectionEvent, Overview, Page, Queues, TimeSeries } from '../api/types'
import { SeriesChart } from '../charts'
import { formatDate, formatDuration, formatNumber, label } from '../lib/format'
import { Badge, Card, DeviceSelect, PageHeader, PERIODS, periodStart, QueryState, Select, Table, Tile, useApi } from '../ui'

const REFRESH = 10_000

export function DashboardPage() {
  const [hours, setHours] = useState('24')
  const [device, setDevice] = useState('')
  const overview = useApi<Overview>('/dashboard/overview', undefined, { refresh: REFRESH })
  const repeated = useApi<Page<AttemptRow>>('/dashboard/attempts', { repeated_only: true, limit: 1 }, { refresh: REFRESH })
  const connectivity = useApi<Connectivity>('/dashboard/connectivity', undefined, { refresh: REFRESH })
  const queues = useApi<Queues>('/dashboard/queues', undefined, { refresh: REFRESH })
  const events = useApi<Page<ConnectionEvent>>('/dashboard/events', { limit: 8 }, { refresh: REFRESH })
  const series = useApi<TimeSeries>('/dashboard/timeseries', { period_from: periodStart(hours), device_id: device }, { refresh: REFRESH })
  const o = overview.data
  return (
    <>
      <PageHeader title="Overview" hint="Data refreshes automatically every 10 seconds." />
      <QueryState query={overview}>
        {o && (
          <div className="tiles">
            <Tile label="Devices" value={o.total_devices} note={`${o.active_devices} active, ${o.total_devices - o.active_devices} other`} />
            <Tile label="Messages" value={formatNumber(o.total_messages)} note={`latest ${formatDate(o.latest_message_received_at)}`} />
            <Tile label="Delivered with ACK" value={formatNumber(o.messages_by_status.acknowledged)} />
            <Tile label="Received, no ACK" value={formatNumber(o.messages_by_status.received)} />
            <Tile label="Delivery failures" value={formatNumber(o.messages_by_status.failed)} />
            <Tile label="Delivery attempts" value={formatNumber(o.total_delivery_attempts)} note={`${repeated.data?.total ?? '…'} retransmissions`} />
          </div>
        )}
      </QueryState>

      <Card title="Communication channel status" note={connectivity.data && `“Not responding” means no activity for more than ${connectivity.data.offline_warning_threshold_minutes} min although the device has not reported a disconnection.`}>
        <QueryState query={connectivity}>
          <Table rows={(connectivity.data?.devices ?? []).map((d) => ({ ...d, id: d.device_id }))} empty="No devices registered yet."
            columns={[
              { title: 'Device', render: (d) => <Link to={`/devices/${d.id}`}>{d.device_uid}</Link> },
              { title: 'Channel', render: (d) => <Badge code={d.state} /> },
              { title: 'Last activity', render: (d) => d.last_seen_at ? `${formatDate(d.last_seen_at)} (${formatDuration(d.seconds_since_last_seen)} ago)` : '—' },
              { title: 'Last event', render: (d) => d.last_event_type ? label(d.last_event_type) : '—' },
              { title: 'No ACK', numeric: true, render: (d) => queues.data?.by_device.find((q) => q.device_id === d.device_id)?.unacknowledged_count ?? '—' },
            ]} />
        </QueryState>
      </Card>

      <div className="filters">
        <Select label="Period" value={hours} onChange={setHours} options={PERIODS} all={null} />
        <DeviceSelect value={device} onChange={setDevice} />
      </div>
      <QueryState query={series}>
        {series.data && (
          <div className={`grid2 ${series.isPlaceholderData ? 'stale' : ''}`}>
            <SeriesChart title="Temperature" unit="°C" form="line" data={series.data} series={[{ key: 'average_temperature', name: 'Average temperature', slot: 1 }]} />
            <SeriesChart title="Light level" unit="lx" form="line" data={series.data} series={[{ key: 'average_light_level', name: 'Average light level', slot: 2 }]} />
          </div>
        )}
      </QueryState>

      <div className="grid2">
        <Card title="Queues by priority">
          <QueryState query={queues}>
            <Table rows={(queues.data?.by_priority ?? []).map((q) => ({ ...q, id: q.priority }))}
              columns={[
                { title: 'Priority', render: (q) => label(q.priority) },
                { title: 'No ACK', numeric: true, render: (q) => q.pending + q.received },
                { title: 'Acknowledged', numeric: true, render: (q) => q.acknowledged },
                { title: 'Failed', numeric: true, render: (q) => q.failed },
                { title: 'Total', numeric: true, render: (q) => q.total },
              ]} />
          </QueryState>
        </Card>
        <Card title="Recent events">
          <QueryState query={events}>
            <Table rows={events.data?.items ?? []}
              columns={[
                { title: 'Time', render: (e) => formatDate(e.occurred_at) },
                { title: 'Device', render: (e) => e.device_uid },
                { title: 'Event', render: (e) => <Badge code={e.event_type} /> },
              ]} />
          </QueryState>
        </Card>
      </div>
    </>
  )
}
