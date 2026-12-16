import { renderWithProviders as renderScreen } from '../../shared/testing/render-with-providers'
import type { LocationSummary } from './locations-api'

export function locationSummary(overrides: Partial<LocationSummary> = {}): LocationSummary {
  return {
    id: 1,
    name: 'Centro',
    address: 'Calle Hidalgo 12, Centro',
    is_active: true,
    active_rooms_count: 0,
    ...overrides,
  }
}

/** Renders a locations screen at its route; the hub is also a route, for the breadcrumb link. */
export function renderWithProviders(ui: React.ReactNode) {
  return renderScreen(ui, {
    path: '/config/locaciones',
    otherRoutes: { '/configuracion': <h1>Hub de configuración</h1> },
  })
}
