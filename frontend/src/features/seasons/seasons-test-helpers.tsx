import { renderWithProviders as renderScreen } from '../../shared/testing/render-with-providers'
import type { RoomTypeSummary } from '../room-types/room-types-api'
import { roomTypeSummary } from '../room-types/room-types-test-helpers'
import type { Season } from './seasons-api'

export function seasonSummary(overrides: Partial<Season> = {}): Season {
  return {
    id: 1,
    name: 'Semana Santa',
    start_date: '2026-03-29',
    end_date: '2026-04-05',
    priority: 5,
    is_active: true,
    rates: [],
    overlapping_seasons: [],
    ...overrides,
  }
}

export const DOBLE = roomTypeSummary({ id: 1, name: 'Doble', base_price: '850.00' })
export const SUITE = roomTypeSummary({
  id: 2,
  name: 'Suite',
  category: 'apartment',
  base_price: '1500.00',
})
export const ANTIGUO = roomTypeSummary({ id: 3, name: 'Antiguo', is_active: false })

/** The two catalogs the screen reads: seasons and room types (the rest of the API is not called). */
export function seasonsApi(
  seasons: Season[],
  roomTypes: RoomTypeSummary[] = [DOBLE, SUITE, ANTIGUO],
) {
  return (path: string) => (path.startsWith('/temporadas') ? seasons : roomTypes)
}

/** Renders the seasons screen at its route; the hub is also a route, for the breadcrumb link. */
export function renderWithProviders(ui: React.ReactNode) {
  return renderScreen(ui, {
    path: '/config/temporadas',
    otherRoutes: { '/configuracion': <h1>Hub de configuración</h1> },
  })
}
