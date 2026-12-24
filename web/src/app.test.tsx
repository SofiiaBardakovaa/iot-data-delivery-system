import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { tokenStore } from './api/client'
import { App } from './App'
import { AuthProvider } from './auth'
import { ToastProvider } from './ui'

type Route = [status: number, body: unknown]
let routes: Record<string, Route>
const calls: { method: string; path: string; auth: string | null; body: unknown }[] = []

const user = (role: string) => ({ id: 'u1', username: 'tester', role, status: 'active', email: 't@example.test', full_name: null, device_id: null, created_at: '', last_login_at: null })
const page = (items: unknown[]) => ({ items, total: items.length, limit: 25, offset: 0 })
const device = { id: 'd1', device_uid: 'ESP32-T', name: 'Test node', description: null, device_type: 'esp32', status: 'active', is_deleted: false, created_at: '2026-12-20T10:00:00Z', last_seen_at: null }

beforeEach(() => {
  calls.length = 0
  HTMLDialogElement.prototype.showModal ??= function (this: HTMLDialogElement) { this.open = true }
  routes = { 'GET /devices': [200, page([device])] }
  vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit) => {
    const path = url.replace('/api/v1', '').split('?')[0]
    calls.push({ method: init.method!, path, auth: (init.headers as Record<string, string>).Authorization ?? null, body: init.body ? JSON.parse(String(init.body)) : null })
    const [status, body] = routes[`${init.method} ${path}`] ?? [200, page([])]
    return new Response(status === 204 ? null : JSON.stringify(body), { status })
  }))
})
afterEach(() => { cleanup(); tokenStore.clear() })

function open(path: string, role?: string) {
  if (role) { tokenStore.set('jwt'); routes['GET /auth/me'] = [200, user(role)] }
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <ToastProvider><AuthProvider><MemoryRouter initialEntries={[path]}><App /></MemoryRouter></AuthProvider></ToastProvider>
    </QueryClientProvider>,
  )
}

describe('authentication', () => {
  it('shows a readable error and stores no token after a wrong password', async () => {
    routes['POST /auth/login'] = [401, { error: { code: 'unauthorized', message: 'Invalid username or password.' } }]
    open('/')
    await userEvent.type(screen.getByLabelText('Username'), 'tester')
    await userEvent.type(screen.getByLabelText('Password'), 'wrong')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect((await screen.findByRole('alert')).textContent).toContain('Incorrect username or password')
    expect(tokenStore.get()).toBeNull()
  })
  it('refuses a DEVICE account', async () => {
    routes['POST /auth/login'] = [200, { access_token: 'jwt', user: user('device') }]
    open('/')
    await userEvent.type(screen.getByLabelText('Username'), 'node')
    await userEvent.type(screen.getByLabelText('Password'), 'secret')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect((await screen.findByRole('alert')).textContent).toContain('cannot access')
    expect(tokenStore.get()).toBeNull()
  })
  it('returns to the login page when the token expires', async () => {
    routes['GET /devices'] = [401, { error: { message: 'Authentication token has expired.' } }]
    open('/devices', 'admin')
    expect((await screen.findByRole('alert')).textContent).toContain('Your session has ended')
    expect(tokenStore.get()).toBeNull()
  })
})

describe('role-dependent interface', () => {
  it('hides administration from a viewer, including direct links', async () => {
    open('/devices', 'viewer')
    await screen.findByText('Test node')
    expect(screen.queryByText('Users')).toBeNull()
    expect(screen.queryByRole('button', { name: 'Add device' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Deactivate' })).toBeNull()
  })
  it('lets an operator change the state but not deactivate a device', async () => {
    open('/devices', 'operator')
    await screen.findByRole('button', { name: 'Status' })
    expect(screen.queryByRole('button', { name: 'Deactivate' })).toBeNull()
  })
})

describe('destructive actions and errors', () => {
  it('sends DELETE only after confirmation, with the JWT', async () => {
    routes['DELETE /devices/d1'] = [204, null]
    open('/devices', 'admin')
    await userEvent.click(await screen.findByRole('button', { name: 'Deactivate' }))
    expect(calls.some((c) => c.method === 'DELETE')).toBe(false)
    const buttons = screen.getAllByRole('button', { name: 'Deactivate', hidden: true })
    await userEvent.click(buttons[buttons.length - 1])
    expect(await screen.findByText('Device deactivated, history preserved.')).toBeTruthy()
    expect(calls.find((c) => c.method === 'DELETE')?.auth).toBe('Bearer jwt')
  })
  it('explains an unavailable server and offers a retry', async () => {
    routes['GET /telemetry'] = [502, 'bad gateway']
    open('/telemetry', 'viewer')
    expect((await screen.findByRole('alert')).textContent).toContain('temporarily unavailable')
    expect(screen.getByRole('button', { name: 'Retry' })).toBeTruthy()
  })
})
