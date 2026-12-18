import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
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
import { mockMatchMedia } from '../../test/match-media'
import { Destination } from '../availability/Destination'
import { cashShiftRecord } from '../cash/cash-test-helpers'
import { registeredPayment } from '../payments/payments-test-helpers'
import { Component as CheckInPage } from './CheckInPage'
import type { CheckInQuote, CheckInQuoteRoom, RoomGuestsInput } from './check-in-api'
import { reservationDetail } from './reservation-detail-test-helpers'
import { Component as ReservationDetailPage } from './ReservationDetailPage'
import type { ReservationDetail } from './reservations-api'

const CHECK_IN_URL = '/reservaciones/44/check-in'

function confirmedToday(overrides: Partial<ReservationDetail> = {}): ReservationDetail {
  return reservationDetail({
    status: 'confirmed',
    hold_expires_at: null,
    confirmed_at: '2025-12-20T15:00:00Z',
    allowed_actions: ['register_payment', 'check_in', 'cancel'],
    account: {
      lodging_total: '2400.00',
      charges_total: '0.00',
      total: '2400.00',
      deposit_required: '1200.00',
      deposit_paid: '1200.00',
      paid_total: '1200.00',
      balance_due: '1200.00',
    },
    rooms: [
      {
        ...reservationDetail().rooms[0],
        id: 7,
        guests_count: 2,
        check_in_date: '2026-03-10',
        check_out_date: '2026-03-13',
      },
    ] as ReservationDetail['rooms'],
    ...overrides,
  })
}

/** What the API quotes for the people asked: 2 included, 150 per extra person and night, 3 nights, 1200 paid. */
function quoteFor(guests: RoomGuestsInput[], paid = 1200): CheckInQuote {
  const people = guests[0]?.guests ?? 2
  const extra = Math.max(0, people - 2)
  const additional = extra * 3 * 150
  const room: CheckInQuoteRoom = {
    reservation_room_id: 7,
    room_id: 1,
    room_code: '101',
    room_type_name: 'Doble',
    guests: people,
    booked_guests: 2,
    included_capacity: 2,
    max_capacity: 4,
    additional_persons: extra,
    nights: 3,
    extra_person_price: '150.00',
    additional_amount: additional.toFixed(2),
    is_out_of_service: false,
  }
  const total = 2400 + additional
  return {
    reservation_id: 44,
    rooms: [room],
    additional_charge_total: additional.toFixed(2),
    lodging_total: '2400.00',
    charges_total: additional.toFixed(2),
    total: total.toFixed(2),
    paid_total: paid.toFixed(2),
    balance_due: (total - paid).toFixed(2),
    out_of_service_room_codes: [],
    blocking_message: null,
  }
}

interface Api {
  reservation?: ReservationDetail
  paid?: () => number
  onQuote?: (guests: RoomGuestsInput[]) => unknown
  onCheckIn?: RequestHandler
  onPay?: RequestHandler
}

function checkInApi({
  reservation = confirmedToday(),
  paid = () => 1200,
  onQuote,
  onCheckIn,
  onPay,
}: Api = {}) {
  const handler: RequestHandler = (path, init) => {
    if (path === '/reservaciones/44') return reservation
    if (path === '/reservaciones/44/checkin/cotizar') {
      const { rooms } = init?.body as { rooms: RoomGuestsInput[] }
      return onQuote ? onQuote(rooms) : quoteFor(rooms, paid())
    }
    if (path === '/reservaciones/44/checkin' && init?.method === 'POST')
      return onCheckIn?.(path, init)
    if (path === '/reservaciones/44/pagos' && init?.method === 'POST') return onPay?.(path, init)
    if (path === '/caja/turno-actual') return cashShiftRecord()
    if (path === '/locaciones') return [{ id: 1, name: 'Torre Norte' }]
    if (path === '/reservaciones/44/historial') return []
    if (path === '/reservaciones/44/correos') return []
    throw new Error(`Unexpected request ${path}`)
  }
  return handler
}

function renderCheckIn(url = CHECK_IN_URL) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  const router = createMemoryRouter(
    [
      {
        path: '/reservaciones/:id/check-in',
        element: (
          <>
            <Link to="/disponibilidad">Ir a disponibilidad</Link>
            <CheckInPage />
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
      {
        path: '/comprobantes/:id',
        element: <Destination title="Comprobante" />,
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

function bodiesTo(api: ReturnType<typeof mockApi>, path: string): unknown[] {
  return api.mock.calls
    .filter(([requested, init]) => requested === path && init?.method === 'POST')
    .map(([, init]) => init?.body)
}

async function waitForBalance(label: string, value: string) {
  await waitFor(() => {
    expect(screen.getByText(label).nextElementSibling).toHaveTextContent(value)
  })
}

describe('CheckInPage', () => {
  beforeEach(() => {
    mockMatchMedia(true)
    signInAs('receptionist')
  })
  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  it('shows the form, the booked people and the balance block with «Cobrar»', async () => {
    mockApi(checkInApi())

    renderCheckIn()

    expect(
      await screen.findByRole('heading', {
        name: 'Check-in de la reservación R-000044',
      }),
    ).toBeVisible()
    expect(screen.getByRole('combobox', { name: /Tipo de identificación/ })).toHaveValue('ine')
    expect(
      await screen.findByRole('spinbutton', {
        name: /Personas en la habitación 101/,
      }),
    ).toHaveValue(2)
    expect(screen.getByLabelText(/Hora real de llegada/)).toHaveAttribute('type', 'datetime-local')
    await waitForBalance('Total', '$2,400.00')
    expect(screen.getByText('Anticipo pagado').nextElementSibling).toHaveTextContent('$1,200.00')
    expect(screen.getByText('Por cobrar').nextElementSibling).toHaveTextContent('$1,200.00')
    expect(screen.getByRole('button', { name: 'Cobrar' })).toBeEnabled()
    expect(screen.getByRole('button', { name: 'Completar check-in' })).toBeDisabled()
  })

  it('quotes again when the people change and shows the extra person charge and the new balance', async () => {
    const user = userEvent.setup()
    const api = mockApi(checkInApi())
    renderCheckIn()
    const people = await screen.findByRole('spinbutton', {
      name: /Personas en la habitación 101/,
    })
    await waitForBalance('Por cobrar', '$1,200.00')

    await user.clear(people)
    await user.type(people, '3')

    await waitForBalance('Por cobrar', '$1,650.00')
    expect(screen.getByText('Total').nextElementSibling).toHaveTextContent('$2,850.00')
    expect(screen.getByRole('list', { name: 'Cargo por persona extra' })).toHaveTextContent(
      'Persona extra en la habitación 101: 1 × 3 noches × $150.00 = $450.00',
    )
    expect(bodiesTo(api, '/reservaciones/44/checkin/cotizar').at(-1)).toEqual({
      rooms: [{ reservation_room_id: 7, guests: 3 }],
    })
  })

  it('shows the refusal of more people than the room admits and keeps completing disabled', async () => {
    const user = userEvent.setup()
    mockApi(
      checkInApi({
        paid: () => 2400,
        onQuote: (rooms) => {
          if ((rooms[0]?.guests ?? 0) > 4) {
            throw apiFailure(422, 'validation_error', 'La habitación 101 admite máximo 4 personas')
          }
          return quoteFor(rooms, 2400)
        },
      }),
    )
    renderCheckIn()
    const people = await screen.findByRole('spinbutton', {
      name: /Personas en la habitación 101/,
    })
    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Completar check-in' })).toBeEnabled()
    })

    await user.clear(people)
    await user.type(people, '5')

    expect(await screen.findByText('La habitación 101 admite máximo 4 personas')).toBeVisible()
    expect(screen.getByRole('button', { name: 'Completar check-in' })).toBeDisabled()
  })

  it('opens the payment with the balance, and with the people so the extra charge can be paid first', async () => {
    const user = userEvent.setup()
    let paid = 1200
    const api = mockApi(
      checkInApi({
        paid: () => paid,
        onPay: () => {
          paid = 2850
          return registeredPayment({ concept: 'balance', total: '1650.00' })
        },
      }),
    )
    renderCheckIn()
    const people = await screen.findByRole('spinbutton', {
      name: /Personas en la habitación 101/,
    })
    await user.clear(people)
    await user.type(people, '3')
    await waitForBalance('Por cobrar', '$1,650.00')

    await user.click(screen.getByRole('button', { name: 'Cobrar' }))
    const dialog = await screen.findByRole('dialog', {
      name: 'Registrar cobro',
    })
    expect(within(dialog).getByRole('combobox', { name: /Concepto/ })).toHaveValue('balance')
    expect(within(dialog).getByRole('textbox', { name: /Monto/ })).toHaveValue('1650.00')
    expect(within(dialog).getByText('Saldo pendiente').nextElementSibling).toHaveTextContent(
      '$1,650.00',
    )
    await user.click(within(dialog).getByRole('button', { name: 'Registrar cobro' }))

    await waitFor(() => {
      expect(bodiesTo(api, '/reservaciones/44/pagos')).toHaveLength(1)
    })
    expect(bodiesTo(api, '/reservaciones/44/pagos')[0]).toMatchObject({
      concept: 'balance',
      check_in_guests: [{ reservation_room_id: 7, guests: 3 }],
    })
    await within(dialog).findByText('Cobro registrado')
    await user.click(within(dialog).getAllByRole('button', { name: 'Cerrar' })[0] as HTMLElement)
    await waitForBalance('Por cobrar', '$0.00')
    expect(screen.getByRole('button', { name: 'Completar check-in' })).toBeEnabled()
    expect(screen.getByRole('button', { name: 'Cobrar' })).toBeDisabled()
  })

  it('completes the check-in with the identification and people and goes to the detail with a notice', async () => {
    const user = userEvent.setup()
    const api = mockApi(
      checkInApi({
        paid: () => 2400,
        onCheckIn: () => ({
          reservation: confirmedToday({
            status: 'in_house',
            allowed_actions: ['check_out'],
          }),
          arrived_at: '2026-03-10T20:00:00Z',
          additional_charge_total: '0.00',
        }),
      }),
    )
    const router = renderCheckIn()
    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Completar check-in' })).toBeEnabled()
    })

    await user.selectOptions(
      screen.getByRole('combobox', { name: /Tipo de identificación/ }),
      'passport',
    )
    await user.type(screen.getByRole('textbox', { name: /Número de identificación/ }), ' G1234567 ')
    await user.click(screen.getByRole('button', { name: 'Completar check-in' }))

    await waitFor(() => {
      expect(router.state.location.pathname).toBe('/reservaciones/44')
    })
    expect(bodiesTo(api, '/reservaciones/44/checkin')).toEqual([
      {
        id_document_type: 'passport',
        id_document_number: 'G1234567',
        rooms: [{ reservation_room_id: 7, guests: 2 }],
      },
    ])
    expect(
      await screen.findByText(/Check-in completado: la reservación está En estancia/),
    ).toBeVisible()
  })

  it('sends the arrival only when it was edited, as the instant of the hotel clock', async () => {
    const user = userEvent.setup()
    const api = mockApi(
      checkInApi({
        paid: () => 2400,
        onCheckIn: () => ({
          reservation: confirmedToday({
            status: 'in_house',
            allowed_actions: [],
          }),
          arrived_at: '2026-01-01T08:00:00Z',
          additional_charge_total: '0.00',
        }),
      }),
    )
    renderCheckIn()
    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Completar check-in' })).toBeEnabled()
    })
    await user.type(screen.getByRole('textbox', { name: /Número de identificación/ }), '123')
    const arrival = screen.getByLabelText(/Hora real de llegada/)
    await user.clear(arrival)
    await user.type(arrival, '2020-03-10T09:15')

    await user.click(screen.getByRole('button', { name: 'Completar check-in' }))

    await waitFor(() => {
      expect(bodiesTo(api, '/reservaciones/44/checkin')).toHaveLength(1)
    })
    expect(bodiesTo(api, '/reservaciones/44/checkin')[0]).toMatchObject({
      arrived_at: '2020-03-10T15:15:00.000Z',
    })
  })

  it('asks for the number of the identification before sending', async () => {
    const user = userEvent.setup()
    const api = mockApi(checkInApi({ paid: () => 2400 }))
    renderCheckIn()
    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Completar check-in' })).toBeEnabled()
    })

    await user.click(screen.getByRole('button', { name: 'Completar check-in' }))

    expect(await screen.findByText('Captura el número de identificación')).toBeVisible()
    expect(bodiesTo(api, '/reservaciones/44/checkin')).toHaveLength(0)
  })

  it('shows the 409 balance_due and quotes again', async () => {
    const user = userEvent.setup()
    const quotes: number[] = []
    mockApi(
      checkInApi({
        paid: () => 2400,
        onQuote: (rooms) => {
          quotes.push(1)
          return quoteFor(rooms, quotes.length > 1 ? 2000 : 2400)
        },
        onCheckIn: () => {
          throw apiFailure(
            409,
            'balance_due',
            'El saldo debe estar cubierto para completar el check-in',
            {
              balance_due: '400.00',
            },
          )
        },
      }),
    )
    renderCheckIn()
    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Completar check-in' })).toBeEnabled()
    })
    await user.type(screen.getByRole('textbox', { name: /Número de identificación/ }), '123')

    await user.click(screen.getByRole('button', { name: 'Completar check-in' }))

    expect(await screen.findByText('Falta cobrar el saldo')).toBeVisible()
    await waitForBalance('Por cobrar', '$400.00')
    expect(screen.getByRole('button', { name: 'Completar check-in' })).toBeDisabled()
  })

  it('shows the 422 of the identification next to its field', async () => {
    const user = userEvent.setup()
    mockApi(
      checkInApi({
        paid: () => 2400,
        onCheckIn: () => {
          throw apiFailure(422, 'validation_error', 'Los datos enviados no son válidos', {
            id_document_number: ['El número de identificación admite máximo 40 caracteres'],
          })
        },
      }),
    )
    renderCheckIn()
    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Completar check-in' })).toBeEnabled()
    })
    await user.type(screen.getByRole('textbox', { name: /Número de identificación/ }), '123')

    await user.click(screen.getByRole('button', { name: 'Completar check-in' }))

    expect(
      await screen.findByText('El número de identificación admite máximo 40 caracteres'),
    ).toBeVisible()
  })

  it('asks before leaving with changes and stays when the user keeps editing', async () => {
    const user = userEvent.setup()
    mockApi(checkInApi())
    const router = renderCheckIn()
    await user.type(await screen.findByRole('textbox', { name: /Número de identificación/ }), '123')

    await user.click(screen.getByRole('link', { name: 'Ir a disponibilidad' }))

    const dialog = await screen.findByRole('dialog', {
      name: '¿Salir sin hacer el check-in?',
    })
    await user.click(within(dialog).getByRole('button', { name: 'Seguir editando' }))
    expect(router.state.location.pathname).toBe(CHECK_IN_URL)
  })

  it('shows the room out of service and keeps completing disabled even with the balance covered', async () => {
    mockApi(
      checkInApi({
        paid: () => 2400,
        onQuote: (rooms) => ({
          ...quoteFor(rooms, 2400),
          out_of_service_room_codes: ['101'],
          blocking_message:
            'La habitación 101 está fuera de servicio: no se puede hacer el check-in',
        }),
      }),
    )

    renderCheckIn()

    expect(await screen.findByText('Hay una habitación fuera de servicio')).toBeVisible()
    expect(screen.getByText(/La habitación 101 está fuera de servicio/)).toBeVisible()
    expect(screen.getByText('Por cobrar').nextElementSibling).toHaveTextContent('$0.00')
    expect(screen.getByRole('button', { name: 'Completar check-in' })).toBeDisabled()
  })

  it('does not offer the check-in of a reservation that cannot do it', async () => {
    mockApi(
      checkInApi({
        reservation: confirmedToday({ allowed_actions: ['cancel'] }),
      }),
    )

    renderCheckIn()

    expect(await screen.findByText('Esta reservación no puede hacer el check-in')).toBeVisible()
    expect(screen.getByText(/estará disponible desde el día de entrada: 10 mar 2026/)).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Completar check-in' })).not.toBeInTheDocument()
  })

  it('says the reservation does not exist', async () => {
    mockApi(() => {
      throw apiFailure(404, 'not_found', 'No existe')
    })

    renderCheckIn()

    expect(await screen.findByText('No encontramos la reservación')).toBeVisible()
  })
})
