import { renderWithProviders as renderScreen } from '../../shared/testing/render-with-providers'
import type { Policies } from './policies-api'

export function policiesSummary(overrides: Partial<Policies> = {}): Policies {
  return {
    deposit_percentage: '50.00',
    hold_hours: 24,
    reschedule_validity_value: 3,
    reschedule_validity_unit: 'month',
    check_in_time: '15:00',
    check_out_time: '12:00',
    timezone: 'America/Mexico_City',
    updated_by: null,
    updated_at: '2026-12-01T16:30:00Z',
    ...overrides,
  }
}

/** Renders the policies screen at its route; the hub is also a route, for the breadcrumb link. */
export function renderWithProviders(ui: React.ReactNode) {
  return renderScreen(ui, {
    path: '/config/politicas',
    otherRoutes: { '/configuracion': <h1>Hub de configuración</h1> },
  })
}
