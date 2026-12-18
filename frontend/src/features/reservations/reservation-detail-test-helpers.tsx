import { UrlProbe } from '../../shared/testing/UrlProbe'
import { renderWithProviders } from '../../shared/testing/render-with-providers'
import type { RequestHandler } from '../../shared/testing/api-test-helpers'
import { Destination } from '../availability/Destination'
import { cashShiftRecord } from '../cash/cash-test-helpers'
import { receiptRecord } from '../payments/payments-test-helpers'
import { Component as ReservationDetailPage } from './ReservationDetailPage'
import type { ExtraCharge } from '../extra-charges/extra-charges-api'
import type { ReservationCharge } from './reservation-charges-api'
import type { ReservationDetail, StatusChange } from './reservations-api'

export function reservationDetail(overrides: Partial<ReservationDetail> = {}): ReservationDetail {
  return {
    id: 44,
    folio: 'R-000044',
    status: 'pending_deposit',
    source: 'phone',
    guest_id: 9,
    guest_name: 'José Muñoz',
    guest_phone: '5512345678',
    guest_email: 'jose@correo.mx',
    deposit_percentage: '50.00',
    hold_expires_at: new Date(Date.now() + 3 * 3600_000 + 20 * 60_000).toISOString(),
    confirmed_at: null,
    actual_check_in_at: null,
    actual_check_out_at: null,
    cancellation_type: null,
    cancelled_at: null,
    notes: null,
    created_at: '2026-03-01T15:00:00Z',
    hotel_timezone: 'America/Mexico_City',
    allowed_actions: ['register_payment', 'reschedule', 'cancel'],
    rollback_target: null,
    account: {
      lodging_total: '2400.00',
      charges_total: '0.00',
      total: '2400.00',
      deposit_required: '1200.00',
      deposit_paid: '0.00',
      paid_total: '0.00',
      balance_due: '2400.00',
    },
    rooms: [
      {
        id: 7,
        room_id: 1,
        room_code: '101',
        room_type_name: 'Doble',
        location_id: 1,
        location_name: 'Centro',
        check_in_date: '2026-03-10',
        check_out_date: '2026-03-12',
        guests_count: 3,
        released_at: null,
        nights: [
          { night: '2026-03-10', room_rate: '800.00', extra_persons: 1, extra_person_rate: '200.00', total: '1000.00' },
          { night: '2026-03-11', room_rate: '800.00', extra_persons: 0, extra_person_rate: '0.00', total: '800.00' },
        ],
        total: '1800.00',
      },
    ],
    payments: [],
    ...overrides,
  }
}

export function statusChange(overrides: Partial<StatusChange> = {}): StatusChange {
  return {
    id: 1,
    from_status: null,
    to_status: 'pending_deposit',
    is_rollback: false,
    reason: null,
    changed_at: '2026-03-01T15:00:00Z',
    changed_by_id: 1,
    changed_by_name: 'Ana López',
    is_system: false,
    ...overrides,
  }
}

/** The API of the detail screen: the reservation (as the test says), its history, emails and the cash dialog. */
export function detailApi(options: {
  reservation: () => ReservationDetail
  history?: StatusChange[]
  charges?: () => ReservationCharge[]
  catalog?: ExtraCharge[]
  onPost?: RequestHandler
}): RequestHandler {
  return (path, init) => {
    if (path === '/reservaciones/44') return options.reservation()
    if (path === '/reservaciones/44/historial') return options.history ?? [statusChange()]
    if (path === '/reservaciones/44/correos') return []
    if (path === '/cargos-extra') return options.catalog ?? []
    if (path === '/reservaciones/44/cargos' && init?.method !== 'POST') {
      return options.charges?.() ?? []
    }
    const postPaths = [
      '/reservaciones/44/regresar-estado',
      '/reservaciones/44/cancelar',
      '/reservaciones/44/no-show',
      '/reservaciones/44/cargos',
    ]
    if (postPaths.includes(path) && init?.method === 'POST') {
      return options.onPost?.(path, init)
    }
    if (path === '/caja/turno-actual') return cashShiftRecord()
    if (path === '/locaciones') return [{ id: 1, name: 'Torre Norte' }]
    if (path === '/comprobantes/31') return receiptRecord()
    throw new Error(`Unexpected request ${path}`)
  }
}

export function renderReservationDetail(search = '') {
  return renderWithProviders(
    <>
      <ReservationDetailPage />
      <UrlProbe />
    </>,
    {
      path: `/reservaciones/44${search}`,
      routePath: '/reservaciones/:id',
      otherRoutes: {
        '/reservaciones': <Destination title="Reservaciones" />,
        '/reservaciones/:id/editar': (
          <>
            <Destination title="Modificar reservación" />
            <UrlProbe />
          </>
        ),
        '/reservaciones/:id/reprogramar': <Destination title="Reprogramar reservación" />,
        '/reservaciones/:id/check-in': <Destination title="Check-in de la reservación" />,
        '/reservaciones/:id/check-out': <Destination title="Check-out de la reservación" />,
        '/huespedes/:id': <Destination title="Huésped" />,
        '/comprobantes/:id': <Destination title="Comprobante" />,
      },
    },
  )
}
