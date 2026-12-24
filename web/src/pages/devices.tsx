import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../api/client'
import type { Device, DeviceDetail, Telemetry, TimeSeries } from '../api/types'
import { useAuth } from '../auth'
import { SeriesChart } from '../charts'
import { delaySeconds, formatDate, formatDuration, formatNumber, label } from '../lib/format'
import {
  Badge, Card, ConfirmDialog, Field, FormModal, PageHeader, PagedTable, PERIODS, periodStart, QueryState, SearchField, Select,
  Table, Tile, useAction, useApi, useDevices,
} from '../ui'

const STATUSES = ['active', 'inactive', 'maintenance', 'offline'].map((s) => [s, label(s)] as [string, string])

function CreateDevice({ onClose }: { onClose: () => void }) {
  const create = useAction((data: Record<string, string>) =>
    api.post('/devices', { device_uid: data.device_uid.trim(), name: data.name.trim(), description: data.description || null }),
  'Device registered.', onClose)
  return (
    <FormModal title="New device" submit="Register" busy={create.isPending} onSubmit={(d) => create.mutate(d)} onClose={onClose}>
      <Field label="Device UID"><input name="device_uid" required minLength={2} maxLength={64} pattern="[A-Za-z0-9._:\-]+" placeholder="ESP32-NODE-01" /></Field>
      <Field label="Name"><input name="name" required maxLength={120} /></Field>
      <Field label="Description"><textarea name="description" maxLength={1000} rows={3} /></Field>
      <p className="note">For the ESP32 to send data, also create a user with the “Device” role linked to this node.</p>
    </FormModal>
  )
}

function EditDevice({ device, onClose }: { device: Device; onClose: () => void }) {
  const save = useAction((data: Record<string, string>) =>
    api.put(`/devices/${device.id}`, { name: data.name.trim(), description: data.description || null }), 'Changes saved.', onClose)
  return (
    <FormModal title={`Edit ${device.device_uid}`} submit="Save" busy={save.isPending} onSubmit={(d) => save.mutate(d)} onClose={onClose}>
      <Field label="Name"><input name="name" required maxLength={120} defaultValue={device.name} /></Field>
      <Field label="Description"><textarea name="description" maxLength={1000} rows={3} defaultValue={device.description ?? ''} /></Field>
    </FormModal>
  )
}

function ChangeStatus({ device, onClose }: { device: Device; onClose: () => void }) {
  const save = useAction((data: Record<string, string>) =>
    api.patch(`/admin/devices/${device.id}/status`, { status: data.status, reason: data.reason || null }), 'Device status changed.', onClose)
  return (
    <FormModal title={`Status of ${device.device_uid}`} submit="Change" busy={save.isPending} onSubmit={(d) => save.mutate(d)} onClose={onClose}>
      <Field label="New status"><select name="status" defaultValue={device.status}>{STATUSES.map(([v, t]) => <option key={v} value={v}>{t}</option>)}</select></Field>
      <Field label="Reason (recorded in the audit log)"><input name="reason" maxLength={500} /></Field>
    </FormModal>
  )
}

export function DevicesPage() {
  const { can } = useAuth()
  const { devices } = useDevices()
  const query = useApi('/devices', { include_deleted: true, limit: 200, sort_by: 'device_uid', sort_order: 'asc' })
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState('')
  const [deleted, setDeleted] = useState(false)
  const [dialog, setDialog] = useState<{ kind: 'create' | 'edit' | 'status' | 'remove'; device?: Device } | null>(null)
  const close = () => setDialog(null)
  const remove = useAction((id: string) => api.delete(`/devices/${id}`), 'Device deactivated, history preserved.', close)

  const needle = search.toLowerCase()
  const rows = devices.filter((d) => (deleted || !d.is_deleted) && (!status || d.status === status)
    && `${d.device_uid} ${d.name}`.toLowerCase().includes(needle))
  return (
    <>
      <PageHeader title="Devices" hint="Registered ESP32 nodes.">
        {can('manageDevices') && <button className="primary" onClick={() => setDialog({ kind: 'create' })}>Add device</button>}
      </PageHeader>
      <div className="filters">
        <SearchField label="Search" placeholder="UID or name" onChange={setSearch} />
        <Select label="Status" value={status} onChange={setStatus} options={[...STATUSES, ['deactivated', label('deactivated')]]} />
        <label className="check"><input type="checkbox" checked={deleted} onChange={(e) => setDeleted(e.target.checked)} /> Show deactivated</label>
      </div>
      <Card>
        <QueryState query={query}>
          <Table rows={rows} empty="No devices match these filters." columns={[
            { title: 'UID', render: (d) => d.is_deleted ? d.device_uid : <Link to={`/devices/${d.id}`}>{d.device_uid}</Link> },
            { title: 'Name', render: (d) => d.name },
            { title: 'Status', render: (d) => <Badge code={d.status} /> },
            { title: 'Last activity', render: (d) => formatDate(d.last_seen_at) },
            ...(can('changeDeviceStatus') ? [{ title: 'Actions', render: (d: Device) => !d.is_deleted && (
              <span className="row-actions">
                <button onClick={() => setDialog({ kind: 'status', device: d })}>Status</button>
                {can('manageDevices') && <button onClick={() => setDialog({ kind: 'edit', device: d })}>Edit</button>}
                {can('manageDevices') && <button className="danger-text" onClick={() => setDialog({ kind: 'remove', device: d })}>Deactivate</button>}
              </span>) }] : []),
          ]} />
        </QueryState>
      </Card>
      {dialog?.kind === 'create' && <CreateDevice onClose={close} />}
      {dialog?.kind === 'edit' && <EditDevice device={dialog.device!} onClose={close} />}
      {dialog?.kind === 'status' && <ChangeStatus device={dialog.device!} onClose={close} />}
      {dialog?.kind === 'remove' && (
        <ConfirmDialog title={`Deactivate ${dialog.device!.device_uid}?`} action="Deactivate" busy={remove.isPending}
          text="The device will no longer be able to send telemetry. The accumulated history stays in the database."
          onConfirm={() => remove.mutate(dialog.device!.id)} onClose={close} />
      )}
    </>
  )
}

export function DeviceDetailsPage() {
  const { id = '' } = useParams()
  const [hours, setHours] = useState('24')
  const detail = useApi<DeviceDetail>(`/dashboard/devices/${id}`, undefined, { refresh: 10_000 })
  const series = useApi<TimeSeries>('/dashboard/timeseries', { device_id: id, period_from: periodStart(hours) }, { refresh: 10_000 })
  const d = detail.data
  return (
    <QueryState query={detail}>
      {d && (
        <>
          <PageHeader title={d.device.device_uid} hint={d.device.name}><Badge code={d.device.status} /></PageHeader>
          <div className="tiles">
            <Tile label="Messages" value={formatNumber(d.delivery_summary.total_messages)} />
            <Tile label="Acknowledged (ACK)" value={formatNumber(d.delivery_summary.acknowledged_count)} />
            <Tile label="No ACK" value={formatNumber(d.delivery_summary.received_count + d.delivery_summary.pending_count)} />
            <Tile label="Average delay" value={formatDuration(d.delivery_summary.average_delivery_delay_seconds)} />
          </div>
          <Card title="Details">
            <dl className="facts">
              <dt>Description</dt><dd>{d.device.description ?? '—'}</dd>
              <dt>Type</dt><dd>{d.device.device_type}</dd>
              <dt>Registered</dt><dd>{formatDate(d.device.created_at)}</dd>
              <dt>Last activity</dt><dd>{formatDate(d.device.last_seen_at)}</dd>
            </dl>
          </Card>
          <div className="filters"><Select label="Chart period" value={hours} onChange={setHours} options={PERIODS} all={null} /></div>
          {series.data && (
            <div className="grid2">
              <SeriesChart title="Temperature" unit="°C" form="line" data={series.data} series={[{ key: 'average_temperature', name: 'Average temperature', slot: 1 }]} />
              <SeriesChart title="Light level" unit="lx" form="line" data={series.data} series={[{ key: 'average_light_level', name: 'Average light level', slot: 2 }]} />
            </div>
          )}
          <Card title="Telemetry history">
            <PagedTable<Telemetry> path={`/devices/${id}/telemetry`} refresh={10_000} columns={[
              { title: 'Measured', render: (m) => formatDate(m.collected_at) },
              { title: '°C', numeric: true, render: (m) => formatNumber(m.temperature, 2) },
              { title: 'lx', numeric: true, render: (m) => formatNumber(m.light_level, 2) },
              { title: 'Delay', numeric: true, render: (m) => formatDuration(delaySeconds(m.collected_at, m.received_at)) },
              { title: 'Delivery', render: (m) => <Badge code={m.delivery_status} /> },
            ]} />
          </Card>
          <Card title="Recent events">
            <Table rows={d.recent_events} columns={[
              { title: 'Time', render: (e) => formatDate(e.occurred_at) },
              { title: 'Event', render: (e) => <Badge code={e.event_type} /> },
              { title: 'Description', render: (e) => e.description ?? '—' },
            ]} />
          </Card>
        </>
      )}
    </QueryState>
  )
}
