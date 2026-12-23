import { describe, expect, it } from 'vitest'

import { ROLE_LABELS, type HotelRole } from '../shared/auth'
import { accessFor, accessForAnyRole, roleCanOpen } from './route-access'

const ROLES = Object.keys(ROLE_LABELS) as HotelRole[]

describe('roleCanOpen', () => {
  it.each(ROLES)('lets %s open a page declared for any role', (role) => {
    expect(roleCanOpen(role, accessForAnyRole().access)).toBe(true)
  })

  it('still checks the modules of the other pages', () => {
    expect(roleCanOpen('manager', accessFor('/reportes').access)).toBe(true)
    expect(roleCanOpen('receptionist', accessFor('/reportes').access)).toBe(false)
  })

  it.each(['/mis-tareas', '/pendientes'] as const)('opens %s only to housekeeping', (path) => {
    expect(roleCanOpen('housekeeping', accessFor(path).access)).toBe(true)
    expect(roleCanOpen('manager', accessFor(path).access)).toBe(false)
    expect(roleCanOpen('receptionist', accessFor(path).access)).toBe(false)
  })
})
