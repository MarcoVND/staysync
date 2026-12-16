import { renderWithProviders as renderScreen } from '../../shared/testing/render-with-providers'
import type { ExtraCharge } from './extra-charges-api'

export function extraChargeSummary(overrides: Partial<ExtraCharge> = {}): ExtraCharge {
  return {
    id: 1,
    name: 'Desayuno',
    suggested_amount: '80.00',
    is_system: false,
    is_active: true,
    ...overrides,
  }
}

/** The four charges every new hotel starts with. */
export const SYSTEM_CHARGES: ExtraCharge[] = [
  extraChargeSummary({ id: 10, name: 'Daños', suggested_amount: '0.00', is_system: true }),
  extraChargeSummary({ id: 11, name: 'Mascota', suggested_amount: '0.00', is_system: true }),
  extraChargeSummary({
    id: 12,
    name: 'Persona adicional',
    suggested_amount: '0.00',
    is_system: true,
  }),
  extraChargeSummary({
    id: 13,
    name: 'Salida tardía',
    suggested_amount: '200.00',
    is_system: true,
  }),
]

/** Renders the extra charges screen at its route; the hub is also a route, for the breadcrumb link. */
export function renderWithProviders(ui: React.ReactNode) {
  return renderScreen(ui, {
    path: '/config/cargos-extra',
    otherRoutes: { '/configuracion': <h1>Hub de configuración</h1> },
  })
}
