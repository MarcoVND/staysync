import { describe, expect, it } from 'vitest'

import { canAny } from '../../shared/auth'
import { PATH_MODULES } from '../route-access'
import { HOUSEKEEPING_MENU, menuItemsForRole, ROLE_LABELS, STAFF_MENU } from './menu-config'

const labelsFor = (role: Parameters<typeof menuItemsForRole>[1], menu = STAFF_MENU) =>
  menuItemsForRole(menu, role).map((item) => item.label)

describe('menu config', () => {
  it('gives the manager every module', () => {
    expect(labelsFor('manager')).toEqual([
      'Inicio',
      'Disponibilidad',
      'Reservaciones',
      'Huéspedes',
      'Habitaciones',
      'Limpieza',
      'Caja',
      'Mantenimiento',
      'Reportes',
      'Configuración',
      'Usuarios',
    ])
  })

  it('hides Reportes, Configuración and Usuarios from the receptionist', () => {
    const labels = labelsFor('receptionist')

    expect(labels).toContain('Limpieza')
    expect(labels).toContain('Caja')
    expect(labels).toContain('Huéspedes')
    expect(labels).not.toContain('Reportes')
    expect(labels).not.toContain('Configuración')
    expect(labels).not.toContain('Usuarios')
  })

  it('gives housekeeping its own four entries and no staff ones except the room board', () => {
    expect(labelsFor('housekeeping', HOUSEKEEPING_MENU)).toEqual([
      'Mis tareas',
      'Pendientes',
      'Reportar falla',
      'Notificaciones',
    ])
    // The only staff screen they can open is the read-only room board (their layout does not list it).
    expect(labelsFor('housekeeping')).toEqual(['Habitaciones'])
    expect(labelsFor('housekeeping')).not.toContain('Limpieza')
  })

  it('only shows paths the role can open, and every item path declares its modules', () => {
    for (const role of ['manager', 'receptionist', 'housekeeping'] as const) {
      for (const menu of [STAFF_MENU, HOUSEKEEPING_MENU]) {
        for (const item of menuItemsForRole(menu, role)) {
          expect(canAny(role, PATH_MODULES[item.path]), `${role} ${item.path}`).toBe(true)
        }
      }
    }
    for (const item of [...STAFF_MENU, ...HOUSEKEEPING_MENU]) {
      expect(PATH_MODULES[item.path].length).toBeGreaterThan(0)
    }
  })

  it('has unique ids and paths', () => {
    const all = [...STAFF_MENU, ...HOUSEKEEPING_MENU]
    expect(new Set(all.map((item) => item.id)).size).toBe(all.length)
    expect(new Set(all.map((item) => item.path)).size).toBe(all.length)
  })

  it('names every role in Spanish', () => {
    expect(ROLE_LABELS).toEqual({
      manager: 'Gerente',
      receptionist: 'Recepcionista',
      housekeeping: 'Personal de limpieza',
    })
  })
})
