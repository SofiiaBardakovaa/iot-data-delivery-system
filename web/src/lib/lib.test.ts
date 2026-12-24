import { describe, expect, it } from 'vitest'
import { buildQuery } from '../api/client'
import { delaySeconds, formatDuration, formatNumber } from './format'
import { can } from './permissions'

describe('formatting', () => {
  it('shows at most two duration units', () => {
    expect([0, 5, 75, 7260, 90061].map(formatDuration)).toEqual(['0 s', '5 s', '1 min 15 s', '2 h 1 min', '1 d 1 h'])
  })
  it('never reports a negative delay when device clocks drift', () => {
    expect(delaySeconds('2026-12-20T10:00:05Z', '2026-12-20T10:00:00Z')).toBe(0)
  })
  it('distinguishes zero from missing data', () => {
    expect(formatNumber(0)).toBe('0')
    expect(formatNumber(null)).toBe('—')
  })
})

describe('query string', () => {
  it('drops empty filters but keeps zero', () => {
    expect(buildQuery({ device_id: '', status: undefined, repeated_only: false, offset: 0, q: 'a b' })).toBe('?offset=0&q=a+b')
  })
})

describe('permissions mirror require_roles() on the server', () => {
  it('limits administration to admin', () => {
    for (const permission of ['manageUsers', 'manageDevices', 'manageSettings', 'viewAudit'] as const) {
      expect(can('admin', permission)).toBe(true)
      for (const role of ['operator', 'viewer', 'device'] as const) expect(can(role, permission)).toBe(false)
    }
  })
  it('lets the operator change device state and use LLM, the viewer only read', () => {
    expect(can('operator', 'changeDeviceStatus') && can('operator', 'explainDelays')).toBe(true)
    expect(can('viewer', 'changeDeviceStatus') || can('viewer', 'explainDelays')).toBe(false)
    expect(can('viewer', 'viewMonitoring')).toBe(true)
    expect(can(undefined, 'viewMonitoring')).toBe(false)
  })
})
