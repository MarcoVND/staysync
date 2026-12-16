import { renderWithProviders as renderScreen } from '../../shared/testing/render-with-providers'
import { Destination } from '../availability/Destination'
import type { Guest, GuestDetail, GuestReservation } from './guests-api'

export function guest(overrides: Partial<Guest> = {}): Guest {
  return {
    id: 9,
    full_name: 'José Muñoz',
    phone: '5512345678',
    email: 'jose@correo.mx',
    origin: 'Puebla',
    notes: null,
    created_at: '2026-01-01T00:00:00Z',
    ...overrides,
  }
}

export function guestReservation(overrides: Partial<GuestReservation> = {}): GuestReservation {
  return {
    reservation_id: 44,
    folio: 'R-000044',
    status: 'pending_deposit',
    check_in: '2026-03-10',
    check_out: '2026-03-13',
    room_codes: ['101', '102'],
    created_at: '2026-03-01T15:00:00Z',
    ...overrides,
  }
}

export function guestDetail(overrides: Partial<GuestDetail> = {}): GuestDetail {
  return { ...guest(), reservations: [guestReservation()], ...overrides }
}

export function renderGuestScreen(ui: React.ReactNode, path: string, routePath = path) {
  return renderScreen(ui, {
    path,
    routePath,
    otherRoutes: {
      '/huespedes/:id': <Destination title="Huésped" />,
      '/reservaciones/:id': <Destination title="Detalle de la reservación" />,
    },
  })
}
