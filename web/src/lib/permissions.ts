import type { Role } from '../api/types'

// Copy of the server rules (require_roles in app/api/v1/*.py), used only to hide
// controls. The API checks every request again and remains the authority.
export const PERMISSIONS = {
  viewMonitoring: { label: 'View devices, telemetry, delivery and statistics', roles: ['admin', 'operator', 'viewer'] },
  viewSyncSessions: { label: 'View synchronization sessions (device: own only)', roles: ['admin', 'operator', 'viewer', 'device'] },
  sendTelemetry: { label: 'Send telemetry, ACKs, events and sessions (device: own only)', roles: ['admin', 'operator', 'device'] },
  explainDelays: { label: 'Request and view LLM delay explanations', roles: ['admin', 'operator'] },
  changeDeviceStatus: { label: 'Change the operational status of a device', roles: ['admin', 'operator'] },
  manageDevices: { label: 'Register, edit and deactivate devices', roles: ['admin'] },
  manageUsers: { label: 'Manage users and roles', roles: ['admin'] },
  manageSettings: { label: 'Change system settings', roles: ['admin'] },
  viewAudit: { label: 'View the audit log', roles: ['admin'] },
} as const satisfies Record<string, { label: string; roles: readonly Role[] }>

export type Permission = keyof typeof PERMISSIONS

export function can(role: Role | undefined, permission: Permission): boolean {
  return role !== undefined && (PERMISSIONS[permission].roles as readonly Role[]).includes(role)
}
