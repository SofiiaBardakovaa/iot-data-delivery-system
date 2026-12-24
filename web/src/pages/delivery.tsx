import { useState } from 'react'
import type { Attempt, AttemptResult, AttemptRow, ConnectionEvent, Page, SyncSession, Telemetry } from '../api/types'
import { delaySeconds, formatDate, formatDuration, formatNumber, label } from '../lib/format'
import {
  Badge, Card, DeviceSelect, Modal, PageHeader, PagedTable, PERIODS, periodStart, QueryState, SearchField, Select, Table, useApi, useDevices,
} from '../ui'

const options = (...codes: string[]) => codes.map((c) => [c, label(c)] as [string, string])
const STATUSES = options('received', 'acknowledged', 'pending', 'failed')

// The database stores the outcome, not the raw code. The API contract maps them one to one.
const HTTP_CODES: Partial<Record<AttemptResult, string>> = {
  accepted: '201 Created', duplicate: '200 OK (duplicate)', acknowledged: '200 OK (ack)',
}
const RETRY_NOTE = 'The server only sees requests that reached it. Failed attempts made while the device was offline show up as an attempt number greater than 1.'

export function TelemetryPage() {
  const { uidOf } = useDevices()
  const [f, setF] = useState({ device_id: '', delivery_status: '', priority: '', source: '', message_uid: '' })
  const [hours, setHours] = useState('')
  const set = (key: keyof typeof f) => (value: string) => setF((old) => ({ ...old, [key]: value }))
  const [setUid] = useState(() => set('message_uid'))
  return (
    <>
      <PageHeader title="Telemetry" hint="All messages stored by the server." />
      <div className="filters">
        <SearchField label="message_uid" placeholder="part of the identifier" onChange={setUid} />
        <DeviceSelect value={f.device_id} onChange={set('device_id')} />
        <Select label="Delivery" value={f.delivery_status} onChange={set('delivery_status')} options={STATUSES} />
        <Select label="Priority" value={f.priority} onChange={set('priority')} options={options('critical', 'high', 'normal', 'low')} />
        <Select label="Source" value={f.source} onChange={set('source')} options={options('esp32_direct', 'android_sync')} />
        <Select label="Measured" value={hours} onChange={setHours} options={PERIODS} all="All time" />
      </div>
      <Card>
        <PagedTable<Telemetry> path="/telemetry" refresh={10_000} filters={{ ...f, collected_from: hours && periodStart(hours) }} columns={[
          { title: 'message_uid', render: (m) => <code>{m.message_uid}</code> },
          { title: 'Device', render: (m) => uidOf(m.device_id) },
          { title: 'Temperature, °C', numeric: true, render: (m) => formatNumber(m.temperature, 2) },
          { title: 'Light level, lx', numeric: true, render: (m) => formatNumber(m.light_level, 2) },
          { title: 'Measured', render: (m) => formatDate(m.collected_at) },
          { title: 'Priority', render: (m) => label(m.priority) },
          { title: 'Source', render: (m) => label(m.source) },
          { title: 'Delivery', render: (m) => <Badge code={m.delivery_status} /> },
        ]} />
      </Card>
    </>
  )
}

function MessageAttempts({ message, onClose }: { message: Telemetry; onClose: () => void }) {
  const query = useApi<Page<Attempt>>(`/telemetry/${message.id}/attempts`)
  return (
    <Modal title="Message path" onClose={onClose}>
      <p><code>{message.message_uid}</code></p>
      <dl className="facts">
        <dt>Measured on the ESP32</dt><dd>{formatDate(message.collected_at)}</dd>
        <dt>Received by the server</dt><dd>{formatDate(message.received_at)}</dd>
        <dt>Acknowledged (ACK)</dt><dd>{formatDate(message.acknowledged_at)}</dd>
      </dl>
      <QueryState query={query}>
        <Table rows={query.data?.items ?? []} columns={[
          { title: 'No.', numeric: true, render: (a) => a.attempt_number },
          { title: 'Time', render: (a) => formatDate(a.attempted_at) },
          { title: 'Result', render: (a) => <Badge code={a.result} /> },
          { title: 'HTTP code', render: (a) => HTTP_CODES[a.result] ?? '—' },
          { title: 'Pause before attempt', numeric: true, render: (a) => formatNumber(a.retry_delay_seconds, 1, 's') },
          { title: 'Note', render: (a) => a.error_description ?? '—' },
        ]} />
      </QueryState>
      <div className="dialog-actions"><button onClick={onClose}>Close</button></div>
    </Modal>
  )
}

export function DeliveryPage() {
  const { uidOf } = useDevices()
  const [device, setDevice] = useState('')
  const [status, setStatus] = useState('')
  const [selected, setSelected] = useState<Telemetry | null>(null)
  return (
    <>
      <PageHeader title="Delivery history" hint="From the measurement on the device to the acknowledgement by the server." />
      <div className="filters">
        <DeviceSelect value={device} onChange={setDevice} />
        <Select label="Delivery status" value={status} onChange={setStatus} options={STATUSES} />
      </div>
      <Card>
        <PagedTable<Telemetry> path="/telemetry" refresh={10_000} filters={{ device_id: device, delivery_status: status, sort_by: 'received_at' }} columns={[
          { title: 'message_uid', render: (m) => <code>{m.message_uid}</code> },
          { title: 'Device', render: (m) => uidOf(m.device_id) },
          { title: 'Received', render: (m) => formatDate(m.received_at) },
          { title: 'Delay', numeric: true, render: (m) => formatDuration(delaySeconds(m.collected_at, m.received_at)) },
          { title: 'ACK', render: (m) => formatDate(m.acknowledged_at) },
          { title: 'Status', render: (m) => <Badge code={m.delivery_status} /> },
          { title: 'Attempts', render: (m) => <button onClick={() => setSelected(m)}>View</button> },
        ]} />
      </Card>
      {selected && <MessageAttempts message={selected} onClose={() => setSelected(null)} />}
    </>
  )
}

export function AttemptsPage() {
  const [device, setDevice] = useState('')
  const [result, setResult] = useState('')
  const [uid, setUid] = useState('')
  const [repeated, setRepeated] = useState(false)
  return (
    <>
      <PageHeader title="Delivery attempts" hint={RETRY_NOTE} />
      <div className="filters">
        <SearchField label="message_uid" placeholder="part of the identifier" onChange={setUid} />
        <DeviceSelect value={device} onChange={setDevice} />
        <Select label="Result" value={result} onChange={setResult} options={options('accepted', 'duplicate', 'acknowledged', 'rejected', 'failed')} />
        <label className="check"><input type="checkbox" checked={repeated} onChange={(e) => setRepeated(e.target.checked)} /> Retransmissions only</label>
      </div>
      <Card>
        <PagedTable<AttemptRow> path="/dashboard/attempts" refresh={10_000} filters={{ device_id: device, result, message_uid: uid, repeated_only: repeated }} columns={[
          { title: 'Time', render: (a) => formatDate(a.attempted_at) },
          { title: 'message_uid', render: (a) => <code>{a.message_uid}</code> },
          { title: 'Device', render: (a) => a.device_uid },
          { title: 'No.', numeric: true, render: (a) => a.attempt_number },
          { title: 'Result', render: (a) => <Badge code={a.result} /> },
          { title: 'HTTP code', render: (a) => HTTP_CODES[a.result] ?? '—' },
          { title: 'Pause', numeric: true, render: (a) => formatNumber(a.retry_delay_seconds, 1, 's') },
          { title: 'Reason / note', render: (a) => a.error_description ?? '—' },
          { title: 'ACK status', render: (a) => <Badge code={a.delivery_status} /> },
        ]} />
      </Card>
    </>
  )
}

export function EventsPage() {
  const [device, setDevice] = useState('')
  const [type, setType] = useState('')
  const [hours, setHours] = useState('')
  return (
    <>
      <PageHeader title="Connection events" hint="Connection losses and recoveries, synchronization start and completion." />
      <div className="filters">
        <DeviceSelect value={device} onChange={setDevice} />
        <Select label="Event" value={type} onChange={setType} options={options('connected', 'disconnected', 'retry_started', 'synchronization_started', 'synchronization_completed', 'synchronization_failed')} />
        <Select label="Period" value={hours} onChange={setHours} options={PERIODS} all="All time" />
      </div>
      <Card>
        <PagedTable<ConnectionEvent> path="/dashboard/events" refresh={10_000} filters={{ device_id: device, event_type: type, occurred_from: hours && periodStart(hours) }} columns={[
          { title: 'Time', render: (e) => formatDate(e.occurred_at) },
          { title: 'Device', render: (e) => e.device_uid },
          { title: 'Event', render: (e) => <Badge code={e.event_type} /> },
          { title: 'Description', render: (e) => e.description ?? '—' },
          { title: 'Additional data', render: (e) => e.metadata ? <code>{Object.entries(e.metadata).map(([k, v]) => `${k}: ${v}`).join(', ')}</code> : '—' },
        ]} />
      </Card>
    </>
  )
}

export function SyncSessionsPage() {
  const [device, setDevice] = useState('')
  const [status, setStatus] = useState('')
  return (
    <>
      <PageHeader title="Synchronization sessions" hint="Transfers of the ESP32 buffer through the Android client (BLE Data Mule)." />
      <div className="filters">
        <DeviceSelect value={device} onChange={setDevice} />
        <Select label="Status" value={status} onChange={setStatus} options={options('in_progress', 'completed', 'partial', 'failed')} />
      </div>
      <Card>
        <PagedTable<SyncSession> path="/sync/sessions" refresh={10_000} filters={{ device_id: device, status }} empty="No sessions yet." columns={[
          { title: 'Started', render: (s) => formatDate(s.started_at) },
          { title: 'Finished', render: (s) => formatDate(s.completed_at) },
          { title: 'Device', render: (s) => s.device_uid },
          { title: 'Client', render: (s) => s.client_identifier ?? '—' },
          { title: 'Status', render: (s) => <Badge code={s.status} /> },
          { title: 'Received', numeric: true, render: (s) => s.messages_received },
          { title: 'New', numeric: true, render: (s) => s.messages_synchronized },
          { title: 'Duplicates', numeric: true, render: (s) => s.messages_duplicated },
          { title: 'Error', render: (s) => s.error_description ?? '—' },
        ]} />
      </Card>
    </>
  )
}
