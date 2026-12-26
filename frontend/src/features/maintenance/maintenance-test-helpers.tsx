import { vi } from 'vitest'

import type { MaintenanceReport } from './maintenance-api'

export function maintenanceReport(changes: Partial<MaintenanceReport> = {}): MaintenanceReport {
  return {
    id: 5,
    room: {
      id: 30,
      code: '101',
      location_id: 10,
      location_name: 'Centro',
      status: 'out_of_service',
    },
    description: 'La regadera gotea',
    status: 'open',
    blocks_room: true,
    has_photo: false,
    reported_by: { id: 2, full_name: 'Mari Limpieza' },
    created_at: '2026-03-10T17:00:00Z',
    resolution_notes: null,
    closed_by: null,
    closed_at: null,
    ...changes,
  }
}

/** jsdom has no object URLs. Returns the spies, to check that every URL is released. */
export function mockObjectUrls() {
  const create = vi.fn(() => 'blob:foto')
  const revoke = vi.fn()
  Object.assign(URL, { createObjectURL: create, revokeObjectURL: revoke })
  return { create, revoke }
}
