import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { createContext, useCallback, useContext, useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { api, type Params } from '../api/client'
import type { Device, Page as PageOf } from '../api/types'
import { LABELS } from '../lib/format'

// ---- data -------------------------------------------------------------------------------------
export function useApi<T>(path: string, params?: Params, options: { refresh?: number; enabled?: boolean } = {}) {
  return useQuery({
    queryKey: [path, params ?? {}],
    queryFn: () => api.get<T>(path, params),
    refetchInterval: options.refresh,
    enabled: options.enabled,
    placeholderData: keepPreviousData, // no skeleton flash when a filter changes
  })
}

export function useDevices() {
  const query = useApi<PageOf<Device>>('/devices', { include_deleted: true, limit: 200, sort_by: 'device_uid', sort_order: 'asc' })
  const devices = query.data?.items ?? []
  return { devices, uidOf: (id: string) => devices.find((d) => d.id === id)?.device_uid ?? id.slice(0, 8) }
}

/** Runs a change, then refreshes all queries and shows a toast. */
export function useAction<V>(run: (variables: V) => Promise<unknown>, success: string, onDone?: () => void) {
  const queryClient = useQueryClient()
  const toast = useToast()
  return useMutation({
    mutationFn: run,
    onSuccess: () => {
      void queryClient.invalidateQueries()
      toast(success, 'good')
      onDone?.()
    },
    onError: (error) => toast(error.message, 'critical'),
  })
}

// ---- toasts -----------------------------------------------------------------------------------
type Toast = { id: number; text: string; tone: 'good' | 'critical' }
const ToastContext = createContext<(text: string, tone: Toast['tone']) => void>(() => {})
export const useToast = () => useContext(ToastContext)

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([])
  const nextId = useRef(0)
  const push = useCallback((text: string, tone: Toast['tone']) => {
    const id = nextId.current++
    setToasts((list) => [...list, { id, text, tone }])
    setTimeout(() => setToasts((list) => list.filter((t) => t.id !== id)), tone === 'good' ? 4000 : 8000)
  }, [])
  return (
    <ToastContext.Provider value={push}>
      {children}
      <div className="toasts" role="status" aria-live="polite">
        {toasts.map((t) => <div key={t.id} className={`toast ${t.tone}`}>{t.text}</div>)}
      </div>
    </ToastContext.Provider>
  )
}

// ---- layout pieces ------------------------------------------------------------------------------
export function PageHeader({ title, hint, children }: { title: string; hint?: string; children?: ReactNode }) {
  return (
    <header className="page-header">
      <div><h1>{title}</h1>{hint && <p>{hint}</p>}</div>
      {children && <div className="actions">{children}</div>}
    </header>
  )
}

export function Card({ title, note, children }: { title?: string; note?: string; children: ReactNode }) {
  return (
    <section className="card">
      {title && <h2>{title}</h2>}
      {note && <p className="note">{note}</p>}
      {children}
    </section>
  )
}

export function Tile({ label, value, note }: { label: string; value: ReactNode; note?: string }) {
  return <div className="tile"><span>{label}</span><strong>{value}</strong>{note && <small>{note}</small>}</div>
}

const ICONS = { good: '●', warning: '▲', critical: '■', neutral: '○' }
/** State is carried by shape and text; color only supports it. */
export function Badge({ code }: { code: string }) {
  const [text, tone] = LABELS[code] ?? [code, 'neutral' as const]
  return <span className={`badge ${tone}`}><i aria-hidden="true">{ICONS[tone]}</i>{text}</span>
}

export function QueryState({ query, children }: {
  query: { isPending: boolean; error: Error | null; data: unknown; refetch: () => unknown }; children: ReactNode
}) {
  if (query.error && query.data === undefined) {
    return (
      <div className="error-box" role="alert">
        <span>{query.error.message}</span><button onClick={() => void query.refetch()}>Retry</button>
      </div>
    )
  }
  if (query.isPending) return <div className="loading" role="status">Loading…</div>
  return <>{query.error && <div className="error-box" role="alert">Could not refresh the data: {query.error.message}</div>}{children}</>
}

// ---- table --------------------------------------------------------------------------------------
export interface Column<T> { title: string; render: (row: T) => ReactNode; numeric?: boolean }

export function Table<T extends { id: string }>({ columns, rows, empty = 'No records found.' }: {
  columns: Column<T>[]; rows: T[]; empty?: string
}) {
  if (rows.length === 0) return <p className="empty">{empty}</p>
  return (
    <div className="table-wrap">
      <table>
        <thead><tr>{columns.map((c) => <th key={c.title} className={c.numeric ? 'num' : ''}>{c.title}</th>)}</tr></thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.id}>{columns.map((c) => <td key={c.title} data-label={c.title} className={c.numeric ? 'num' : ''}>{c.render(row)}</td>)}</tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

const PAGE_SIZE = 25
/** Server-side paginated table: filters go to the API, not to the loaded page. */
export function PagedTable<T extends { id: string }>({ path, filters = {}, columns, refresh, empty }: {
  path: string; filters?: Params; columns: Column<T>[]; refresh?: number; empty?: string
}) {
  const [offset, setOffset] = useState(0)
  const filterKey = JSON.stringify(filters)
  const [appliedFilters, setAppliedFilters] = useState(filterKey)
  if (filterKey !== appliedFilters) { // back to the first page when a filter changes
    setAppliedFilters(filterKey)
    setOffset(0)
  }
  const query = useApi<PageOf<T>>(path, { ...filters, limit: PAGE_SIZE, offset }, { refresh })
  const total = query.data?.total ?? 0
  return (
    <QueryState query={query}>
      <div className={query.isPlaceholderData ? 'stale' : ''}>
        <Table columns={columns} rows={query.data?.items ?? []} empty={empty} />
      </div>
      {total > 0 && (
        <nav className="pager" aria-label="Pages">
          <span>{offset + 1}–{Math.min(offset + PAGE_SIZE, total)} of {total}</span>
          <button disabled={offset === 0} onClick={() => setOffset(offset - PAGE_SIZE)}>Previous</button>
          <button disabled={offset + PAGE_SIZE >= total} onClick={() => setOffset(offset + PAGE_SIZE)}>Next</button>
        </nav>
      )}
    </QueryState>
  )
}

// ---- form controls -------------------------------------------------------------------------------
export function Field({ label, children }: { label: string; children: ReactNode }) {
  return <label className="field"><span>{label}</span>{children}</label>
}

export function Select({ label, value, onChange, options, all = 'All' }: {
  label: string; value: string; onChange: (value: string) => void; options: [string, string][]; all?: string | null
}) {
  return (
    <Field label={label}>
      <select value={value} onChange={(e) => onChange(e.target.value)}>
        {all !== null && <option value="">{all}</option>}
        {options.map(([code, text]) => <option key={code} value={code}>{text}</option>)}
      </select>
    </Field>
  )
}

export function DeviceSelect({ value, onChange, all }: { value: string; onChange: (v: string) => void; all?: string | null }) {
  const { devices } = useDevices()
  const options = devices.filter((d) => !d.is_deleted).map((d) => [d.id, d.device_uid] as [string, string])
  return <Select label="Device" value={value} onChange={onChange} options={options} all={all} />
}

export function SearchField({ label, onChange, placeholder }: { label: string; onChange: (v: string) => void; placeholder?: string }) {
  const [text, setText] = useState('')
  useEffect(() => {
    const timer = setTimeout(() => onChange(text.trim()), 300)
    return () => clearTimeout(timer)
  }, [text, onChange])
  return <Field label={label}><input type="search" value={text} placeholder={placeholder} onChange={(e) => setText(e.target.value)} /></Field>
}

export const PERIODS: [string, string][] = [['1', 'Last hour'], ['24', 'Last 24 hours'], ['168', 'Last 7 days'], ['720', 'Last 30 days']]
/** Start of the period rounded to a minute so that the query key stays stable between renders. */
export function periodStart(hours: string): string {
  const minute = Math.floor(Date.now() / 60000) * 60000
  return new Date(minute - Number(hours) * 3600_000).toISOString()
}

// ---- dialogs --------------------------------------------------------------------------------------
export function Modal({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => { ref.current?.showModal?.() }, [])
  return (
    <dialog ref={ref} aria-label={title} onCancel={(e) => { e.preventDefault(); onClose() }}>
      <h2>{title}</h2>
      {children}
    </dialog>
  )
}

export function FormModal({ title, submit, busy, onSubmit, onClose, children }: {
  title: string; submit: string; busy: boolean; onSubmit: (data: Record<string, string>) => void; onClose: () => void; children: ReactNode
}) {
  const handle = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    onSubmit(Object.fromEntries(new FormData(event.currentTarget)) as Record<string, string>)
  }
  return (
    <Modal title={title} onClose={onClose}>
      <form onSubmit={handle}>
        {children}
        <div className="dialog-actions">
          <button type="button" onClick={onClose}>Cancel</button>
          <button className="primary" disabled={busy}>{busy ? 'Saving…' : submit}</button>
        </div>
      </form>
    </Modal>
  )
}

export function ConfirmDialog({ title, text, action, busy, onConfirm, onClose }: {
  title: string; text: string; action: string; busy?: boolean; onConfirm: () => void; onClose: () => void
}) {
  return (
    <Modal title={title} onClose={onClose}>
      <p>{text}</p>
      <div className="dialog-actions">
        <button onClick={onClose}>Cancel</button>
        <button className="danger" disabled={busy} onClick={onConfirm}>{action}</button>
      </div>
    </Modal>
  )
}
