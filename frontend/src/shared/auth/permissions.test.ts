import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

import { can, canAny, homePathFor, ROLE_MODULES } from './permissions'

// The API test `test_hotel_matrix_matches_the_shared_fixture` checks this same file.
const fixture = JSON.parse(
  readFileSync(resolve(__dirname, '../../../../backend/tests/fixtures/role-access.json'), 'utf-8'),
) as { hotel: Record<string, string[]> }

describe('permissions', () => {
  it('has exactly the same matrix as the API (shared fixture)', () => {
    expect(ROLE_MODULES).toEqual(fixture.hotel)
  })

  it('gives the manager every permission of the receptionist', () => {
    for (const module of ROLE_MODULES.receptionist) expect(can('manager', module)).toBe(true)
  })

  it('keeps reports and configuration for the manager only', () => {
    expect(can('manager', 'reports')).toBe(true)
    expect(can('receptionist', 'reports')).toBe(false)
    expect(can('housekeeping', 'configuration')).toBe(false)
    expect(can('receptionist', 'configuration')).toBe(false)
  })

  it('canAny is true when one module is enough', () => {
    expect(canAny('receptionist', ['dashboard', 'reservations'])).toBe(true)
    expect(canAny('housekeeping', ['dashboard', 'reservations'])).toBe(false)
    expect(canAny('manager', [])).toBe(false)
  })

  it('sends manager and receptionist to / and housekeeping to /mis-tareas after the login', () => {
    expect(homePathFor('manager')).toBe('/')
    expect(homePathFor('receptionist')).toBe('/')
    expect(homePathFor('housekeeping')).toBe('/mis-tareas')
  })
})
