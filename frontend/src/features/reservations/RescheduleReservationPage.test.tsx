import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, Link, RouterProvider } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { hotelSessionStore } from '../../shared/auth'
import { ToastProvider } from '../../shared/design-system'
import {
  apiFailure,
  mockApi,
  signInAs,
  type RequestHandler,
} from '../../shared/testing/api-test-helpers'
import { Destination } from '../availability/Destination'
import type { AvailabilityResponse } from '../availability/availability-api'
import { Component as ReservationDetailPage } from './ReservationDetailPage'
import { Component as RescheduleReservationPage } from './RescheduleReservationPage'
import { reservationDetail } from './reservation-detail-test-helpers'
import { quoteFor, ROOM_101, ROOM_102, roomTakenError } from './reservations-test-helpers'
import type {
  ModifiedReservation,
  ReschedulingWindow,
  ReservationDetail,
  StayChangeQuote,
} from './reservations-api'

const RESCHEDULE_URL = '/reservaciones/44/reprogramar'

/** Deadline 20 March: the guest may sleep until that night and leave on the 21st. */
function validity(overrides: Partial<ReschedulingWindow> = {}): ReschedulingWindow {
  return {
    confirmed_at: '2025-12-20T15:00:00Z',
    deadline: '2026-03-20',
    is_within_validity: true,
    earliest_check_in: '2026-03-05',
    latest_check_out: '2026-03-21',
    ...overrides,
  }
}

function confirmedReservation(overrides: Partial<ReservationDetail> = {}): ReservationDetail {
  return reservationDetail({
    status: 'confirmed',
    allowed_actions: ['register_payment', 'reschedule', 'cancel'],
    hold_expires_at: null,
    confirmed_at: '2025-12-20T15:00:00Z',
    ...overrides,
  })
}

function change(overrides: Partial<StayChangeQuote> = {}): StayChangeQuote {
  const quote = quoteFor([{ room: ROOM_101, guests: 3 }])
  return {
    check_in: '2026-03-10',
    check_out: '2026-03-13',
    nights: 3,
    rooms: quote.rooms,
    deposit_percentage: '50.00',
    previous_total: '1800.00',
    new_total: '2400.00',
    difference: '600.00',
    previous_deposit_required: '900.00',
    new_deposit_required: '1200.00',
    paid_total: '1000.00',
    deposit_shortfall: '200.00',
    ...overrides,
  }
}

interface Api {
  reservation?: ReservationDetail
  window?: ReschedulingWindow | (() => never)
  onQuote?: RequestHandler
  onReschedule?: RequestHandler
}

function rescheduleApi({
  reservation = confirmedReservation(),
  window = validity(),
  onQuote,
  onReschedule,
}: Api = {}) {
  let free = [ROOM_101, ROOM_102]
  const handler: RequestHandler = (path, init) => {
    if (path === '/reservaciones/44') return reservation
    if (path === '/reservaciones/44/vigencia')
      return typeof window === 'function' ? window() : window
    if (path === '/reservaciones/44/cotizar-reprogramacion') return onQuote?.(path, init)
    if (path === '/reservaciones/44/reprogramar') return onReschedule?.(path, init)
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
    throw new Error(`Unexpected request ${path}`)
  }
  return {
    handler,
    takeRoom101() {
      free = [ROOM_102]
    },
  }
}

function renderReschedule(url = RESCHEDULE_URL) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  const router = createMemoryRouter(
    [
      {
        path: '/reservaciones/:id/reprogramar',
        element: (
          <>
            <Link to="/disponibilidad">Ir a disponibilidad</Link>
            <RescheduleReservationPage />
          </>
        ),
      },
      { path: '/reservaciones/:id', element: <ReservationDetailPage /> },
      {
        path: '/reservaciones',
        element: <Destination title="Reservaciones" />,
      },
      { path: '/huespedes/:id', element: <Destination title="Huésped" /> },
      {
        path: '/disponibilidad',
        element: <Destination title="Disponibilidad" />,
      },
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

function requestsTo(api: ReturnType<typeof mockApi>, path: string, method: string): unknown[] {
  return api.mock.calls
    .filter(
      ([requested, init]) =>
        requested === path && (init as { method?: string } | undefined)?.method === method,
    )
    .map(([, init]) => (init as { body: unknown }).body)
}

describe('RescheduleReservationPage', () => {
  beforeEach(() => {
    signInAs('receptionist')
  })
  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  it('shows the deadline of the validity and the form with the current stay', async () => {
    mockApi(rescheduleApi().handler)

    renderReschedule()

    expect(
      await screen.findByRole('heading', {
        name: 'Reprogramar la reservación R-000044',
      }),
    ).toBeVisible()
    expect(screen.getByText('Fecha límite: 20 mar 2026')).toBeVisible()
    expect(await screen.findByRole('checkbox', { name: '101', checked: true })).toBeVisible()
    expect(screen.getByRole('button', { name: 'Llegada y salida' })).toHaveTextContent(
      '10 mar 2026 – 12 mar 2026',
    )
    expect(screen.getByRole('button', { name: 'Cotizar reprogramación' })).toBeEnabled()
    expect(screen.queryByRole('button', { name: 'Reprogramar' })).not.toBeInTheDocument()
  })

  it('does not let the calendar pick days before today nor after the last day to leave', async () => {
    const user = userEvent.setup()
    mockApi(rescheduleApi().handler)
    renderReschedule()
    await screen.findByRole('checkbox', { name: '101', checked: true })

    await user.click(screen.getByRole('button', { name: 'Llegada y salida' }))

    expect(screen.getByRole('button', { name: /\b4 de marzo/ })).toBeDisabled()
    expect(screen.getByRole('button', { name: /\b5 de marzo/ })).toBeEnabled()
    // The guest may leave on the day after the deadline, not later.
    expect(screen.getByRole('button', { name: /\b21 de marzo/ })).toBeEnabled()
    expect(screen.getByRole('button', { name: /\b22 de marzo/ })).toBeDisabled()
  })

  it('blocks the quote when the current dates are outside the validity', async () => {
    mockApi(rescheduleApi({ window: validity({ earliest_check_in: '2026-03-11' }) }).handler)

    renderReschedule()

    expect(await screen.findByText(/Las fechas quedan fuera de lo permitido\./)).toBeVisible()
    expect(screen.getByRole('button', { name: 'Cotizar reprogramación' })).toBeDisabled()
  })

  it('blocks the screen with a message and no form once the validity has ended', async () => {
    const api = mockApi(
      rescheduleApi({
        window: validity({ deadline: '2026-01-31', is_within_validity: false }),
      }).handler,
    )

    renderReschedule()

    expect(await screen.findByText('La vigencia del anticipo terminó')).toBeVisible()
    expect(screen.getByText(/La vigencia terminó el 31 ene 2026/)).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Llegada y salida' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Cotizar reprogramación' })).not.toBeInTheDocument()
    expect(api.mock.calls.some(([path]) => String(path).startsWith('/disponibilidad'))).toBe(false)
  })

  it('compares the totals and shows the deposit that moves with the reservation', async () => {
    const user = userEvent.setup()
    mockApi(rescheduleApi({ onQuote: () => change() }).handler)
    renderReschedule()
    await screen.findByRole('checkbox', { name: '101', checked: true })

    await user.click(screen.getByRole('button', { name: 'Cotizar reprogramación' }))

    expect(await screen.findByText('Comparación de la reprogramación')).toBeVisible()
    expect(screen.getByText('Total anterior').nextSibling).toHaveTextContent('$1,800.00')
    expect(screen.getByText('Nuevo total').nextSibling).toHaveTextContent('$2,400.00')
    expect(screen.getByText('Diferencia').nextSibling).toHaveTextContent('+$600.00')
    expect(screen.getByText('Anticipo pagado que se traslada').nextSibling).toHaveTextContent(
      '$1,000.00',
    )
    expect(screen.getByRole('button', { name: 'Reprogramar' })).toBeEnabled()
  })

  it('sends the new stay, then returns to the detail saying it was rescheduled and the guest was emailed', async () => {
    const user = userEvent.setup()
    const rescheduled: ModifiedReservation = {
      ...change(),
      status: 'confirmed',
      guest_notified: true,
    }
    const api = mockApi(
      rescheduleApi({
        onQuote: () => change(),
        onReschedule: () => rescheduled,
      }).handler,
    )
    renderReschedule()
    await user.click(await screen.findByRole('checkbox', { name: '102', checked: false }))
    await user.click(screen.getByRole('button', { name: 'Cotizar reprogramación' }))

    await user.click(await screen.findByRole('button', { name: 'Reprogramar' }))

    const expected = {
      check_in: '2026-03-10',
      check_out: '2026-03-12',
      rooms: [
        { room_id: 1, guests: 3 },
        { room_id: 2, guests: 1 },
      ],
    }
    expect(requestsTo(api, '/reservaciones/44/cotizar-reprogramacion', 'POST')).toEqual([expected])
    expect(requestsTo(api, '/reservaciones/44/reprogramar', 'POST')).toEqual([expected])
    expect(
      await screen.findByText(/La reservación se reprogramó y el anticipo pagado se trasladó/),
    ).toBeVisible()
    expect(screen.getByText(/Se avisó al huésped por correo\./)).toBeVisible()
    expect(
      screen.queryByRole('dialog', { name: '¿Salir sin reprogramar?' }),
    ).not.toBeInTheDocument()
  })

  it('warns when the guest has no email, before and after rescheduling', async () => {
    const user = userEvent.setup()
    const rescheduled: ModifiedReservation = {
      ...change(),
      status: 'confirmed',
      guest_notified: false,
    }
    mockApi(
      rescheduleApi({
        reservation: confirmedReservation({ guest_email: null }),
        onQuote: () => change(),
        onReschedule: () => rescheduled,
      }).handler,
    )
    renderReschedule()
    expect(
      await screen.findByText(
        'El huésped no tiene correo: no se le avisará del cambio. Avísale por otro medio.',
      ),
    ).toBeVisible()
    await screen.findByRole('checkbox', { name: '101', checked: true })
    await user.click(screen.getByRole('button', { name: 'Cotizar reprogramación' }))

    await user.click(await screen.findByRole('button', { name: 'Reprogramar' }))

    expect(
      await screen.findByText(/El huésped no tiene correo: avísale por otro medio\./),
    ).toBeVisible()
  })

  it('shows the message of the API when the dates are outside the validity (422)', async () => {
    const user = userEvent.setup()
    const message = 'Las nuevas fechas deben quedar dentro de la vigencia del anticipo.'
    mockApi(
      rescheduleApi({
        onQuote: () => {
          throw apiFailure(422, 'outside_validity', message)
        },
      }).handler,
    )
    renderReschedule()
    await screen.findByRole('checkbox', { name: '101', checked: true })

    await user.click(screen.getByRole('button', { name: 'Cotizar reprogramación' }))

    expect(await screen.findByText(message)).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Reprogramar' })).not.toBeInTheDocument()
  })

  it('shows the message of the API when the new total is below what was paid (422)', async () => {
    const user = userEvent.setup()
    const message = 'El nuevo total ($900.00) es menor a lo ya pagado ($1,000.00).'
    mockApi(
      rescheduleApi({
        onQuote: () => {
          throw apiFailure(422, 'total_below_paid', message)
        },
      }).handler,
    )
    renderReschedule()
    await screen.findByRole('checkbox', { name: '101', checked: true })

    await user.click(screen.getByRole('button', { name: 'Cotizar reprogramación' }))

    expect(await screen.findByText('El nuevo total es menor a lo pagado')).toBeVisible()
    expect(screen.getByText(message)).toBeVisible()
  })

  it('keeps what was captured and flags the room when it was taken first (409)', async () => {
    const user = userEvent.setup()
    const api = rescheduleApi({
      onQuote: () => change(),
      onReschedule: () => {
        api.takeRoom101()
        throw roomTakenError()
      },
    })
    mockApi(api.handler)
    renderReschedule()
    await user.click(await screen.findByRole('checkbox', { name: '102', checked: false }))
    await user.click(screen.getByRole('button', { name: 'Cotizar reprogramación' }))

    await user.click(await screen.findByRole('button', { name: 'Reprogramar' }))

    expect(await screen.findByText('Cambió la disponibilidad')).toBeVisible()
    expect(screen.getByRole('checkbox', { name: '102', checked: true })).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Reprogramar' })).not.toBeInTheDocument()
  })

  it('asks to confirm before leaving with changes', async () => {
    const user = userEvent.setup()
    mockApi(rescheduleApi().handler)
    renderReschedule()
    await user.click(await screen.findByRole('checkbox', { name: '102', checked: false }))

    await user.click(screen.getByRole('link', { name: 'Ir a disponibilidad' }))

    const dialog = await screen.findByRole('dialog', {
      name: '¿Salir sin reprogramar?',
    })
    expect(
      within(dialog).getByText('Perderás las fechas y habitaciones que elegiste.'),
    ).toBeVisible()
  })

  it('says the reservation cannot be rescheduled when it is not confirmed', async () => {
    mockApi(
      rescheduleApi({
        reservation: reservationDetail({
          status: 'pending_deposit',
          allowed_actions: ['register_payment', 'modify', 'cancel'],
        }),
      }).handler,
    )

    renderReschedule()

    expect(await screen.findByText('Esta reservación no se puede reprogramar')).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Cotizar reprogramación' })).not.toBeInTheDocument()
  })

  it('says the reservation does not exist on a 404', async () => {
    mockApi(() => {
      throw apiFailure(404, 'not_found', 'No se encontró el recurso solicitado')
    })

    renderReschedule()

    expect(await screen.findByText('No encontramos la reservación')).toBeVisible()
  })
})
