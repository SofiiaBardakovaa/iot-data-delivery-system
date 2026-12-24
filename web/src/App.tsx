import { useState } from 'react'
import { NavLink, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { useAuth } from './auth'
import { ROLE_LABELS } from './lib/format'
import type { Permission } from './lib/permissions'
import { AuditPage, RolesPage, SettingsPage, SystemPage, UsersPage } from './pages/admin'
import { AnalyticsPage } from './pages/analytics'
import { AttemptsPage, DeliveryPage, EventsPage, SyncSessionsPage, TelemetryPage } from './pages/delivery'
import { DashboardPage } from './pages/dashboard'
import { DeviceDetailsPage, DevicesPage } from './pages/devices'
import { LoginPage } from './pages/login'

interface Item { to: string; text: string; page: React.ReactNode; need: Permission }
const NAVIGATION: { group: string; items: Item[] }[] = [
  { group: 'Monitoring', items: [
    { to: '/', text: 'Overview', page: <DashboardPage />, need: 'viewMonitoring' },
    { to: '/devices', text: 'Devices', page: <DevicesPage />, need: 'viewMonitoring' },
    { to: '/telemetry', text: 'Telemetry', page: <TelemetryPage />, need: 'viewMonitoring' },
    { to: '/analytics', text: 'Analytics', page: <AnalyticsPage />, need: 'viewMonitoring' },
  ] },
  { group: 'Delivery', items: [
    { to: '/delivery', text: 'Delivery history', page: <DeliveryPage />, need: 'viewMonitoring' },
    { to: '/attempts', text: 'Delivery attempts', page: <AttemptsPage />, need: 'viewMonitoring' },
    { to: '/events', text: 'Connection events', page: <EventsPage />, need: 'viewMonitoring' },
    { to: '/sync', text: 'Synchronization sessions', page: <SyncSessionsPage />, need: 'viewSyncSessions' },
  ] },
  { group: 'Administration', items: [
    { to: '/users', text: 'Users', page: <UsersPage />, need: 'manageUsers' },
    { to: '/roles', text: 'Roles and permissions', page: <RolesPage />, need: 'viewMonitoring' },
    { to: '/settings', text: 'Settings', page: <SettingsPage />, need: 'manageSettings' },
    { to: '/audit', text: 'Audit log', page: <AuditPage />, need: 'viewAudit' },
    { to: '/system', text: 'System status', page: <SystemPage />, need: 'viewMonitoring' },
  ] },
]

export function App() {
  const { user, loading, logout, can } = useAuth()
  const [menuOpen, setMenuOpen] = useState(false)
  const location = useLocation()

  if (loading) return <div className="loading" role="status">Loading…</div>
  if (!user) return <LoginPage />

  const visible = NAVIGATION.map((g) => ({ ...g, items: g.items.filter((i) => can(i.need)) })).filter((g) => g.items.length)
  return (
    <div className="layout">
      <aside className={menuOpen ? 'open' : ''}>
        <div className="brand"><img src="/icon.svg" alt="" /><span>IoT Data<br />Delivery Control</span>
          <button className="menu" aria-expanded={menuOpen} onClick={() => setMenuOpen(!menuOpen)}>Menu</button>
        </div>
        <nav aria-label="Main navigation" onClick={() => setMenuOpen(false)}>
          {visible.map((g) => (
            <div key={g.group}><h3>{g.group}</h3>
              {g.items.map((i) => <NavLink key={i.to} to={i.to} end={i.to === '/'}>{i.text}</NavLink>)}
            </div>
          ))}
        </nav>
        <div className="account"><strong>{user.username}</strong><span>{ROLE_LABELS[user.role]}</span><button onClick={logout}>Sign out</button></div>
      </aside>
      <main key={location.pathname}>
        <Routes>
          {visible.flatMap((g) => g.items).map((i) => <Route key={i.to} path={i.to} element={i.page} />)}
          <Route path="/devices/:id" element={<DeviceDetailsPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
    </div>
  )
}
