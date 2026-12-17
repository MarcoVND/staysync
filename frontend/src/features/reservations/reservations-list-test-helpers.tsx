import { UrlProbe } from '../../shared/testing/UrlProbe'
import { renderWithProviders } from '../../shared/testing/render-with-providers'
import { Destination } from '../availability/Destination'
import { Component as ReservationsPage } from './ReservationsPage'
import type { ReservationPage, ReservationSummary } from './reservations-api'

export function reservationSummary(overrides: Partial<ReservationSummary> = {}): ReservationSummary {
  return {
    id: 44,
    folio: 'R-000044',
    status: 'pending_deposit',
    guest_id: 9,
    guest_name: 'José Muñoz',
    check_in_date: '2026-03-10',
    check_out_date: '2026-03-13',
    room_codes: ['101', '102'],
    location_names: ['Centro'],
    hold_expires_at: '2026-03-02T15:00:00Z',
    total: '2400.00',
    paid_total: '500.00',
    balance_due: '1900.00',
    ...overrides,
  }
}

export function reservationPage(
  items: ReservationSummary[],
  overrides: Partial<ReservationPage> = {},
): ReservationPage {
  return { items, total: items.length, page: 1, page_size: 10, ...overrides }
}

export function renderReservationsList(search = '') {
  return renderWithProviders(
    <>
      <ReservationsPage />
      <UrlProbe />
    </>,
    {
      path: `/reservaciones${search}`,
      routePath: '/reservaciones',
      otherRoutes: {
        '/reservaciones/:id': <Destination title="Detalle de la reservación" />,
        '/reservaciones/nueva': <Destination title="Nueva reservación" />,
      },
    },
  )
}
