import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { api, request } from '../api/client'
import type { AuditLog, Readiness, Role, Setting, User } from '../api/types'
import { useAuth } from '../auth'
import { formatDate, label, ROLE_LABELS } from '../lib/format'
import { PERMISSIONS } from '../lib/permissions'
import {
  Badge, Card, ConfirmDialog, Field, FormModal, PageHeader, PagedTable, QueryState, SearchField, Select, Tile, useAction, useApi, useDevices,
} from '../ui'

const ROLES = Object.entries(ROLE_LABELS) as [Role, string][]

function RoleFields({ role: initial, deviceId }: { role: Role; deviceId?: string | null }) {
  const [role, setRole] = useState<Role>(initial)
  const { devices } = useDevices()
  return (
    <>
      <Field label="Role"><select name="role" value={role} onChange={(e) => setRole(e.target.value as Role)}>{ROLES.map(([v, t]) => <option key={v} value={v}>{t}</option>)}</select></Field>
      {role === 'device' && (
        <Field label="Linked device"><select name="device_id" required defaultValue={deviceId ?? ''}>
          <option value="" disabled>Select a device</option>
          {devices.filter((d) => !d.is_deleted).map((d) => <option key={d.id} value={d.id}>{d.device_uid}</option>)}
        </select></Field>
      )}
    </>
  )
}

export function UsersPage() {
  const { user: me } = useAuth()
  const [role, setRole] = useState('')
  const [status, setStatus] = useState('')
  const [dialog, setDialog] = useState<{ kind: 'create' | 'role' | 'status'; user?: User; next?: User['status'] } | null>(null)
  const close = () => setDialog(null)
  const create = useAction((d: Record<string, string>) => api.post('/admin/users', {
    username: d.username.trim(), email: d.email.trim(), full_name: d.full_name || null, password: d.password, role: d.role, device_id: d.device_id || null,
  }), 'User created.', close)
  const changeRole = useAction((d: Record<string, string>) =>
    api.patch(`/admin/users/${dialog!.user!.id}/role`, { role: d.role, device_id: d.device_id || null }), 'Role changed.', close)
  const changeStatus = useAction((v: { id: string; status: string }) => api.patch(`/admin/users/${v.id}/status`, { status: v.status }), 'Account status changed.', close)
  return (
    <>
      <PageHeader title="Users"><button className="primary" onClick={() => setDialog({ kind: 'create' })}>Add user</button></PageHeader>
      <div className="filters">
        <Select label="Role" value={role} onChange={setRole} options={ROLES} />
        <Select label="Status" value={status} onChange={setStatus} options={['active', 'blocked', 'deactivated'].map((s) => [s, label(s)])} />
      </div>
      <Card>
        <PagedTable<User> path="/admin/users" filters={{ role, status }} columns={[
          { title: 'User', render: (u) => u.username },
          { title: 'Full name', render: (u) => u.full_name ?? '—' },
          { title: 'Email', render: (u) => u.email },
          { title: 'Role', render: (u) => ROLE_LABELS[u.role] },
          { title: 'Status', render: (u) => <Badge code={u.status} /> },
          { title: 'Last sign-in', render: (u) => formatDate(u.last_login_at) },
          { title: 'Actions', render: (u) => u.id === me?.id ? <span className="note">this is you</span> : (
            <span className="row-actions">
              <button onClick={() => setDialog({ kind: 'role', user: u })}>Role</button>
              {u.status === 'active'
                ? <button className="danger-text" onClick={() => setDialog({ kind: 'status', user: u, next: 'blocked' })}>Block</button>
                : <button onClick={() => changeStatus.mutate({ id: u.id, status: 'active' })}>Activate</button>}
            </span>) },
        ]} />
      </Card>
      {dialog?.kind === 'create' && (
        <FormModal title="New user" submit="Create" busy={create.isPending} onSubmit={(d) => create.mutate(d)} onClose={close}>
          <Field label="Username"><input name="username" required minLength={3} maxLength={64} pattern="[A-Za-z0-9._\-]+" autoComplete="off" /></Field>
          <Field label="Email"><input name="email" type="email" required /></Field>
          <Field label="Full name"><input name="full_name" maxLength={120} /></Field>
          <Field label="Password (at least 8 characters)"><input name="password" type="password" required minLength={8} maxLength={128} autoComplete="new-password" /></Field>
          <RoleFields role="viewer" />
        </FormModal>
      )}
      {dialog?.kind === 'role' && (
        <FormModal title={`Role of ${dialog.user!.username}`} submit="Change" busy={changeRole.isPending} onSubmit={(d) => changeRole.mutate(d)} onClose={close}>
          <RoleFields role={dialog.user!.role} deviceId={dialog.user!.device_id} />
        </FormModal>
      )}
      {dialog?.kind === 'status' && (
        <ConfirmDialog title={`Block ${dialog.user!.username}?`} action="Block" busy={changeStatus.isPending}
          text="The user will lose access immediately: existing tokens will stop working. The account can be activated again."
          onConfirm={() => changeStatus.mutate({ id: dialog.user!.id, status: dialog.next! })} onClose={close} />
      )}
    </>
  )
}

export function RolesPage() {
  return (
    <>
      <PageHeader title="Roles and permissions" hint="The server defines and enforces these rules. The web client only hides unavailable actions." />
      <Card>
        <div className="table-wrap"><table>
          <thead><tr><th>Permission</th>{ROLES.map(([r, t]) => <th key={r}>{t}</th>)}</tr></thead>
          <tbody>{Object.entries(PERMISSIONS).map(([key, p]) => (
            <tr key={key}><td data-label="Permission">{p.label}</td>{ROLES.map(([r, t]) => (
              <td key={r} data-label={t}>{(p.roles as readonly Role[]).includes(r) ? '✓ yes' : '–'}</td>))}</tr>
          ))}</tbody>
        </table></div>
      </Card>
    </>
  )
}

const SETTING_TITLES: Record<string, string> = {
  max_telemetry_batch_size: 'Maximum telemetry batch size',
  offline_warning_threshold_minutes: '“Not responding” threshold, min',
  delivery_delay_warning_seconds: 'Delivery delay threshold, s',
  queue_backlog_warning_threshold: 'Unacknowledged queue threshold',
  log_level: 'Logging level (informational)',
  llm_analytics_enabled: 'LLM analytics (informational)',
}

export function SettingsPage() {
  const query = useApi<Setting[]>('/admin/settings')
  const [edited, setEdited] = useState<Setting | null>(null)
  const save = useAction((d: Record<string, string>) => api.patch(`/admin/settings/${edited!.key}`, { value: d.value }), 'Setting saved.', () => setEdited(null))
  return (
    <>
      <PageHeader title="Settings" hint="Operational thresholds are stored in the database. Secrets and addresses are set in the .env file." />
      <QueryState query={query}>
        <Card>
          <div className="table-wrap"><table>
            <thead><tr><th>Parameter</th><th>Value</th><th>Updated</th><th>Actions</th></tr></thead>
            <tbody>{query.data?.map((s) => (
              <tr key={s.id}>
                <td data-label="Parameter"><div>{SETTING_TITLES[s.key] ?? s.key}<br /><code>{s.key}</code></div></td>
                <td data-label="Value"><strong>{s.value}</strong></td>
                <td data-label="Updated">{formatDate(s.updated_at)}</td>
                <td data-label="Actions"><button onClick={() => setEdited(s)}>Change</button></td>
              </tr>))}</tbody>
          </table></div>
        </Card>
      </QueryState>
      {edited && (
        <FormModal title={SETTING_TITLES[edited.key] ?? edited.key} submit="Save" busy={save.isPending} onSubmit={(d) => save.mutate(d)} onClose={() => setEdited(null)}>
          <Field label="Value">
            {edited.value_type === 'bool'
              ? <select name="value" defaultValue={edited.value}><option value="true">true</option><option value="false">false</option></select>
              : <input name="value" required maxLength={255} defaultValue={edited.value} inputMode={edited.value_type === 'string' ? 'text' : 'decimal'} />}
          </Field>
          <p className="note">{edited.description}</p>
        </FormModal>
      )}
    </>
  )
}

export function AuditPage() {
  const [action, setAction] = useState('')
  const [entity, setEntity] = useState('')
  const [result, setResult] = useState('')
  return (
    <>
      <PageHeader title="Audit log" hint="Entries cannot be changed or deleted through the API." />
      <div className="filters">
        <SearchField label="Action (exact name)" placeholder="user.create" onChange={setAction} />
        <Select label="Object" value={entity} onChange={setEntity} options={[['user', 'User'], ['device', 'Device'], ['system_setting', 'Settings']]} />
        <Select label="Result" value={result} onChange={setResult} options={['success', 'failure', 'denied'].map((r) => [r, label(r)])} />
      </div>
      <Card>
        <PagedTable<AuditLog> path="/admin/audit-logs" filters={{ action, entity_type: entity, result }} columns={[
          { title: 'Time', render: (l) => formatDate(l.created_at) },
          { title: 'Actor', render: (l) => `${l.actor_username} (${l.actor_role})` },
          { title: 'Action', render: (l) => <code>{l.action}</code> },
          { title: 'Result', render: (l) => <Badge code={l.result} /> },
          { title: 'Details', render: (l) => l.details ?? '—' },
          { title: 'Changes', render: (l) => l.new_value ? (
            <details><summary>Show</summary><pre>{JSON.stringify({ before: l.previous_value, after: l.new_value }, null, 1)}</pre></details>) : '—' },
        ]} />
      </Card>
    </>
  )
}

export function SystemPage() {
  const ready = useQuery({
    queryKey: ['ready'], refetchInterval: 5000, retry: false,
    // 503 still carries a useful body, so it is read instead of being thrown.
    queryFn: async () => {
      const response = await fetch('/ready')
      if (response.status !== 503) return request<Readiness>('GET', '/ready')
      const body = await response.json().catch(() => null) as Readiness | null
      if (!body) throw new Error('The API is unavailable.')
      return body
    },
  })
  const r = ready.data
  const state = (ok: boolean, good: string, bad: string) => <span className={`badge ${ok ? 'good' : 'critical'}`}><i aria-hidden="true">{ok ? '●' : '■'}</i>{ok ? good : bad}</span>
  return (
    <>
      <PageHeader title="System status" hint="The /ready check runs every 5 seconds." />
      <div className="tiles">
        <Tile label="Web client" value={state(true, 'Running', '')} />
        <Tile label="Backend API" value={ready.isPending ? '…' : state(!ready.error, 'Running', 'Unavailable')} note={r && `version ${r.version}, ${r.environment}`} />
        <Tile label="PostgreSQL" value={ready.isPending ? '…' : state(!ready.error && r?.database === 'connected', 'Connected', 'Unavailable')} />
        <Tile label="Migrations" value={ready.isPending ? '…' : state(!ready.error && r?.schema_revision === r?.expected_revision, 'Applied', 'Mismatch')} note={r?.schema_revision ?? undefined} />
      </div>
      {ready.error && <div className="error-box" role="alert">{ready.error.message}</div>}
    </>
  )
}
