import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import { createMemoryRouter, Link, RouterProvider } from 'react-router'

import { ToastProvider } from '../../shared/design-system'
import { apiFailure, type RequestHandler } from '../../shared/testing/api-test-helpers'
import { Destination } from '../availability/Destination'
import type { AvailabilityResponse, AvailableRoom } from '../availability/availability-api'
import type { Guest } from '../guests/guests-api'
import { Component as NewReservationPage } from './NewReservationPage'
import type {
  CreatedReservation,
  QuotedRoom,
  ReservationQuote,
} from './reservations-api'

export const STAY_QUERY =
  'llegada=2026-03-10&salida=2026-03-13&habitaciones=1,2&personas=2'
export const NEW_RESERVATION_URL = `/reservaciones/nueva?${STAY_QUERY}`
export const HOLD_EXPIRES_AT = '2026-03-02T15:00:00Z'

export function freeRoom(overrides: Partial<AvailableRoom> = {}): AvailableRoom {
  return {
    id: 1,
    code: '101',
    location: { id: 1, name: 'Centro' },
    room_type: { id: 1, name: 'Doble', category: 'room' },
    included_capacity: 2,
    max_capacity: 4,
    nightly_rate: '800.00',
    estimated_total: '2400.00',
    ...overrides,
  }
}

export const ROOM_101 = freeRoom()
export const ROOM_102 = freeRoom({ id: 2, code: '102', max_capacity: 2 })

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

function quotedRoom(room: AvailableRoom, guests: number): QuotedRoom {
  const extra = Math.max(0, guests - room.included_capacity)
  const nights = ['2026-03-10', '2026-03-11', '2026-03-12'].map((night) => ({
    night,
    room_rate: '800.00',
    season_id: null,
    season_name: null,
    extra_persons: extra,
    extra_person_rate: '150.00',
    total: (800 + extra * 150).toFixed(2),
  }))
  return {
    room_id: room.id,
    code: room.code,
    location: room.location,
    room_type: room.room_type,
    guests,
    included_capacity: room.included_capacity,
    max_capacity: room.max_capacity,
    extra_persons: extra,
    exceeds_included_capacity: extra > 0,
    nights,
    total: (3 * (800 + extra * 150)).toFixed(2),
  }
}

export function quoteFor(rooms: readonly { room: AvailableRoom; guests: number }[]): ReservationQuote {
  const quoted = rooms.map(({ room, guests }) => quotedRoom(room, guests))
  const total = quoted.reduce((sum, room) => sum + Number(room.total), 0)
  return {
    check_in: '2026-03-10',
    check_out: '2026-03-13',
    nights: 3,
    rooms: quoted,
    total: total.toFixed(2),
    deposit_percentage: '50.00',
    deposit_required: (total / 2).toFixed(2),
    hold_hours: 24,
    hold_expires_at: HOLD_EXPIRES_AT,
  }
}

export const roomTakenError = () =>
  apiFailure(
    409,
    'room_not_available',
    'Otra reservación tomó una de las habitaciones. Revisa la disponibilidad y elige de nuevo.',
    { room_ids: [1] },
  )

export interface ReservationsApi {
  free: AvailableRoom[]
  guests: Guest[]
  /** What the quote answers: a quote, or a function that throws. */
  onQuote?: RequestHandler
  onCreate?: RequestHandler
}

/** A hotel API for the wizard: free rooms, guest search, quote and creation. */
/** The cash shift the payment dialog of the success screen finds open. */
const OPEN_SHIFT = {
  id: 5,
  user_id: 1,
  location_id: 1,
  location_name: 'Centro',
  opening_float: '500.00',
  opened_at: '2026-03-01T15:00:00Z',
  closed_at: null,
}

export function reservationsApi({
  free,
  guests,
  onQuote,
  onCreate,
}: ReservationsApi): RequestHandler {
  return (path, init) => {
    if (path.startsWith('/disponibilidad')) {
      const response: AvailabilityResponse = {
        check_in: '2026-03-10',
        check_out: '2026-03-13',
        nights: 3,
        guests: 1,
        rooms: free,
      }
      return response
    }
    if (path.startsWith('/huespedes')) {
      const query = new URLSearchParams(path.split('?')[1]).get('q') ?? ''
      return guests.filter((candidate) =>
        candidate.full_name
          .normalize('NFD')
          .replace(/\p{Diacritic}/gu, '')
          .toLowerCase()
          .includes(query.toLowerCase()),
      )
    }
    if (path === '/reservaciones/cotizar') return onQuote?.(path, init)
    if (path === '/reservaciones') return onCreate?.(path, init)
    if (path === '/caja/turno-actual') return OPEN_SHIFT
    throw new Error(`Unexpected request: ${path}`)
  }
}

export function created(
  quote: ReservationQuote,
  guestOverrides: Partial<Guest> = {},
): CreatedReservation {
  return {
    ...quote,
    id: 44,
    folio: 'R-000044',
    status: 'pending_deposit',
    source: 'phone',
    guest: guest(guestOverrides),
  }
}

/** The wizard inside a data router (`useBlocker` needs one), with a link to leave it and the pages it links to. */
export function renderWizard(url: string = NEW_RESERVATION_URL) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const router = createMemoryRouter(
    [
      {
        path: '/reservaciones/nueva',
        element: (
          <>
            <Link to="/disponibilidad">Ir a disponibilidad</Link>
            <NewReservationPage />
          </>
        ),
      },
      { path: '/reservaciones/:id', element: <Destination title="Detalle de la reservación" /> },
      { path: '/disponibilidad', element: <Destination title="Disponibilidad" /> },
    ],
    { initialEntries: [url] },
  )
  render(
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <RouterProvider router={router} />
      </ToastProvider>
    </QueryClientProvider>,
  )
  return router
}
