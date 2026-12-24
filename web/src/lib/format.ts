const dateTime = new Intl.DateTimeFormat('en-GB', {
  day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit', second: '2-digit',
})

export function formatDate(value: string | null | undefined): string {
  return value ? dateTime.format(new Date(value)).replace(',', '') : '—'
}

export function formatNumber(value: number | null | undefined, digits = 1, unit = ''): string {
  if (value === null || value === undefined) return '—'
  return value.toLocaleString('en-GB', { maximumFractionDigits: digits }) + (unit && ` ${unit}`)
}

/** 5 → "5 s", 75 → "1 min 15 s", 7260 → "2 h 1 min". */
export function formatDuration(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined) return '—'
  const total = Math.max(0, Math.round(seconds))
  const parts: [number, string][] = [
    [Math.floor(total / 86400), 'd'], [Math.floor((total % 86400) / 3600), 'h'],
    [Math.floor((total % 3600) / 60), 'min'], [total % 60, 's'],
  ]
  const first = parts.findIndex(([n]) => n > 0)
  if (first < 0) return '0 s'
  return parts.slice(first, first + 2).filter(([n]) => n > 0).map(([n, unit]) => `${n} ${unit}`).join(' ')
}

export function delaySeconds(collected: string, received: string): number {
  return Math.max(0, (Date.parse(received) - Date.parse(collected)) / 1000)
}

export function bucketLabel(iso: string, bucketSeconds: number): string {
  const date = new Date(iso)
  const time = date.toLocaleTimeString('en-GB', {
    hour: '2-digit', minute: '2-digit', ...(bucketSeconds < 60 && { second: '2-digit' }),
  })
  const day = date.toLocaleDateString('en-GB', { day: '2-digit', month: '2-digit' })
  if (bucketSeconds >= 86400) return day
  return bucketSeconds >= 1800 ? `${day} ${time}` : time
}

type Tone = 'good' | 'warning' | 'critical' | 'neutral'
export const LABELS: Record<string, [string, Tone]> = {
  // devices and users
  active: ['Active', 'good'], inactive: ['Inactive', 'neutral'], offline: ['Offline', 'critical'],
  maintenance: ['Maintenance', 'warning'], deactivated: ['Deactivated', 'neutral'], blocked: ['Blocked', 'critical'],
  // channel
  online: ['Online', 'good'], silent: ['Not responding', 'warning'], never_connected: ['Never connected', 'neutral'],
  // delivery
  pending: ['Pending', 'warning'], received: ['Received, no ACK', 'warning'], acknowledged: ['Acknowledged (ACK)', 'good'],
  failed: ['Failed', 'critical'], accepted: ['Accepted', 'good'], duplicate: ['Duplicate', 'warning'], rejected: ['Rejected', 'critical'],
  // events
  connected: ['Connected', 'good'], disconnected: ['Connection lost', 'critical'],
  retry_started: ['Retry started', 'warning'], synchronization_started: ['Synchronization started', 'neutral'],
  synchronization_completed: ['Synchronization completed', 'good'], synchronization_failed: ['Synchronization failed', 'critical'],
  // sessions and analyses
  in_progress: ['In progress', 'warning'], completed: ['Completed', 'good'], partial: ['Partial', 'warning'], processing: ['Processing', 'warning'],
  // audit
  success: ['Success', 'good'], failure: ['Failure', 'critical'], denied: ['Denied', 'critical'],
  // priority and confidence
  low: ['Low', 'neutral'], normal: ['Normal', 'neutral'], high: ['High', 'warning'], critical: ['Critical', 'critical'],
  // source
  esp32_direct: ['ESP32 direct', 'neutral'], android_sync: ['Android (BLE)', 'neutral'],
}
export const ROLE_LABELS = { admin: 'Administrator', operator: 'Operator', viewer: 'Viewer', device: 'Device' }

export const label = (code: string) => LABELS[code]?.[0] ?? code
