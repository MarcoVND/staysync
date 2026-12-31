import { describe, expect, it } from 'vitest'

import { changeLines } from './hotel-history'
import type { PlatformLogEntry } from './hotels-api'

function entry(overrides: Partial<PlatformLogEntry>): PlatformLogEntry {
  return {
    id: 1,
    action: 'hotel_updated',
    entity_type: 'hotel',
    entity_id: 1,
    actor_name: 'Administrador',
    created_at: '2026-12-30T20:22:00Z',
    old_values: null,
    new_values: null,
    ...overrides,
  }
}

describe('changeLines', () => {
  it('lists only the values set when the hotel was created, with the status in Spanish', () => {
    expect(
      changeLines(
        entry({
          action: 'hotel_created',
          new_values: {
            name: 'Hotel Sol',
            status: 'trial',
            contact_email: null,
            contact_phone: '',
            slug: 'hotel-sol',
          },
        }),
      ),
    ).toEqual(['Nombre: Hotel Sol', 'Identificador: hotel-sol', 'Estado: Prueba'])
  })

  it('shows before and after when something changed', () => {
    expect(
      changeLines(
        entry({ old_values: { contact_phone: null }, new_values: { contact_phone: '443 312 4567' } }),
      ),
    ).toEqual(['Teléfono de contacto: vacío → 443 312 4567'])
  })

  it('shows a status change with its reason', () => {
    expect(
      changeLines(
        entry({
          action: 'hotel_suspended',
          old_values: { status: 'active' },
          new_values: { reason: 'Falta de pago', status: 'suspended' },
        }),
      ),
    ).toEqual(['Estado: Activo → Suspendido', 'Motivo: Falta de pago'])
  })
})
