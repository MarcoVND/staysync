import { renderWithProviders as renderScreen } from '../../shared/testing/render-with-providers'
import type { RoomTypeSummary } from './room-types-api'

export function roomTypeSummary(overrides: Partial<RoomTypeSummary> = {}): RoomTypeSummary {
  return {
    id: 1,
    name: 'Doble',
    category: 'room',
    description: 'Dos camas matrimoniales',
    included_capacity: 2,
    max_capacity: 4,
    base_price: '850.00',
    extra_person_price: '150.00',
    is_active: true,
    rooms_count: 0,
    active_rooms_count: 0,
    ...overrides,
  }
}

/** Renders the room types screen at its route; the hub is also a route, for the breadcrumb link. */
export function renderWithProviders(ui: React.ReactNode) {
  return renderScreen(ui, {
    path: '/config/tipos',
    otherRoutes: { '/configuracion': <h1>Hub de configuración</h1> },
  })
}
