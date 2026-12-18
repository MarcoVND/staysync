import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider } from 'react-router'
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
import type { AccountStatement, LateCheckoutSuggestion } from './check-out-api'
import { Component as CheckOutPage } from './CheckOutPage'
import type { ReservationCharge } from './reservation-charges-api'
import { reservationDetail } from './reservation-detail-test-helpers'
import { Component as ReservationDetailPage } from './ReservationDetailPage'
import type { ReservationDetail } from './reservations-api'

const CHECK_OUT_URL = '/reservaciones/44/check-out'
const LATE_CHECKOUT: LateCheckoutSuggestion = {
  extra_charge_type_id: 9,
  name: 'Salida tardía',
  suggested_amount: '300.00',
}

function inHouse(overrides: Partial<ReservationDetail> = {}): ReservationDetail {
  return reservationDetail({
    status: 'in_house',
    hold_expires_at: null,
    allowed_actions: ['register_payment', 'add_charge', 'check_out'],
    ...overrides,
  })
}

function charge(overrides: Partial<ReservationCharge> = {}): ReservationCharge {
  return {
    id: 5,
    extra_charge_type_id: null,
    description: 'Lavandería',
    reservation_room_id: null,
    room_code: null,
    quantity: 2,
    unit_amount: '50.00',
    subtotal: '100.00',
    created_by_id: 1,
    created_by_name: 'Ana López',
    created_at: '2026-03-11T15:00:00Z',
    ...overrides,
  }
}

/** The account of the stay: 1800 of lodging and what is paid; the charges and the suggestion as the test says. */
function statementOf(
  paid: number,
  options: {
    charges?: ReservationCharge[]
    suggestion?: LateCheckoutSuggestion | null
  } = {},
): AccountStatement {
  const { charges = [], suggestion = null } = options
  const chargesTotal = charges.reduce((sum, item) => sum + Number(item.subtotal), 0)
  const total = 1800 + chargesTotal
  const detail = reservationDetail()
  return {
    reservation_id: 44,
    folio: 'R-000044',
    status: 'in_house',
    guest_name: 'José Muñoz',
    hotel_timezone: 'America/Mexico_City',
    actual_check_out_at: null,
    rooms: detail.rooms,
    charges,
    payments:
      paid > 0
        ? [
            {
              payment_id: 31,
              receipt_number: 'C-000007',
              concept: 'deposit',
              created_at: '2026-03-01T15:30:00Z',
              total: paid.toFixed(2),
              methods: ['cash', 'transfer'],
              lines: [
                { method: 'cash', amount: '500.00' },
                { method: 'transfer', amount: (paid - 500).toFixed(2) },
              ],
            },
          ]
        : [],
    account: {
      lodging_total: '1800.00',
      charges_total: chargesTotal.toFixed(2),
      total: total.toFixed(2),
      deposit_required: '900.00',
      deposit_paid: Math.min(paid, 900).toFixed(2),
      paid_total: paid.toFixed(2),
      balance_due: (total - paid).toFixed(2),
    },
    late_checkout_suggestion: suggestion,
  }
}

interface Api {
  reservation?: ReservationDetail
  statement?: () => AccountStatement
  onCheckOut?: RequestHandler
  onPay?: RequestHandler
  onCharge?: RequestHandler
}

function checkOutApi({
  reservation = inHouse(),
  statement = () => statementOf(1800),
  onCheckOut,
  onPay,
  onCharge,
}: Api = {}) {
  const handler: RequestHandler = (path, init) => {
    if (path === '/reservaciones/44') return reservation
    if (path === '/reservaciones/44/estado-cuenta') return statement()
    if (path === '/reservaciones/44/checkout' && init?.method === 'POST') {
      return onCheckOut?.(path, init)
    }
    if (path === '/reservaciones/44/pagos' && init?.method === 'POST') return onPay?.(path, init)
    if (path === '/reservaciones/44/cargos' && init?.method === 'POST')
      return onCharge?.(path, init)
    if (path === '/caja/turno-actual') return cashShiftRecord()
    if (path === '/locaciones') return [{ id: 1, name: 'Torre Norte' }]
    if (path === '/reservaciones/44/historial') return []
    if (path === '/reservaciones/44/correos') return []
    if (path === '/reservaciones/44/cargos') return []
    throw new Error(`Unexpected request ${path}`)
  }
  return handler
}

function renderCheckOut(url = CHECK_OUT_URL) {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  const router = createMemoryRouter(
    [
      { path: '/reservaciones/:id/check-out', element: <CheckOutPage /> },
      { path: '/reservaciones/:id', element: <ReservationDetailPage /> },
      {
        path: '/reservaciones',
        element: <Destination title="Reservaciones" />,
      },
      { path: '/huespedes/:id', element: <Destination title="Huésped" /> },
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

function figure(label: string): HTMLElement {
  return screen.getByText(label, { selector: 'dt' }).nextElementSibling as HTMLElement
}

describe('CheckOutPage', () => {
  beforeEach(() => {
    mockMatchMedia(true)
    signInAs('receptionist')
  })
  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  it('shows the lodging per night, the charges, the payments with their methods and the totals', async () => {
    mockApi(
      checkOutApi({
        statement: () => statementOf(1800, { charges: [charge()] }),
      }),
    )

    renderCheckOut()

    expect(
      await screen.findByRole('heading', {
        name: 'Check-out de la reservación R-000044',
      }),
    ).toBeVisible()
    const nights = await screen.findByRole('table', {
      name: 'Noches de la habitación 101',
    })
    expect(within(nights).getAllByRole('row')).toHaveLength(3)
    expect(within(nights).getByText('1 × $200.00')).toBeVisible()
    const charges = screen.getByRole('table', {
      name: 'Cargos extra de la reservación',
    })
    expect(within(charges).getByText('Lavandería')).toBeVisible()
    const payments = screen.getByRole('table', {
      name: 'Pagos de la reservación',
    })
    expect(within(payments).getByText('Efectivo $500.00, Transferencia $1,300.00')).toBeVisible()
    expect(figure('Total')).toHaveTextContent('$1,900.00')
    expect(figure('Pagado')).toHaveTextContent('$1,800.00')
    expect(figure('Saldo')).toHaveTextContent('$100.00')
  })

  it('keeps «Confirmar check-out» disabled while there is a balance and offers «Cobrar»', async () => {
    mockApi(checkOutApi({ statement: () => statementOf(1000) }))

    renderCheckOut()

    expect(await screen.findByRole('button', { name: 'Cobrar' })).toBeEnabled()
    expect(screen.getByRole('button', { name: 'Confirmar check-out' })).toBeDisabled()
  })

  it('enables «Confirmar check-out» at $0 and has no «Cobrar»', async () => {
    mockApi(checkOutApi())

    renderCheckOut()

    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Confirmar check-out' })).toBeEnabled()
    })
    expect(screen.queryByRole('button', { name: 'Cobrar' })).not.toBeInTheDocument()
  })

  it('collects the balance, refreshes the account and then enables the confirmation', async () => {
    const user = userEvent.setup()
    let paid = 1000
    const api = mockApi(
      checkOutApi({
        statement: () => statementOf(paid),
        onPay: () => {
          paid = 1800
          return registeredPayment({ concept: 'balance', total: '800.00' })
        },
      }),
    )
    renderCheckOut()
    await user.click(await screen.findByRole('button', { name: 'Cobrar' }))
    const dialog = await screen.findByRole('dialog', {
      name: 'Registrar cobro',
    })
    expect(within(dialog).getByRole('textbox', { name: /Monto/ })).toHaveValue('800.00')

    await user.click(within(dialog).getByRole('button', { name: 'Registrar cobro' }))
    await within(dialog).findByText('Cobro registrado')
    await user.click(
      within(dialog).getAllByRole('button', {
        name: 'Cerrar',
      })[0] as HTMLElement,
    )

    await waitFor(() => {
      expect(figure('Saldo')).toHaveTextContent('$0.00')
    })
    expect(bodiesTo(api, '/reservaciones/44/pagos')).toHaveLength(1)
    expect(screen.getByRole('button', { name: 'Confirmar check-out' })).toBeEnabled()
    expect(screen.queryByRole('button', { name: 'Cobrar' })).not.toBeInTheDocument()
  })

  it('suggests the late check-out charge and adds it only when «Agregar» is pressed', async () => {
    const user = userEvent.setup()
    let added = false
    const api = mockApi(
      checkOutApi({
        statement: () =>
          added
            ? statementOf(1800, {
                charges: [charge({ description: 'Salida tardía', subtotal: '300.00' })],
              })
            : statementOf(1800, { suggestion: LATE_CHECKOUT }),
        onCharge: () => {
          added = true
          return charge({
            extra_charge_type_id: 9,
            description: 'Salida tardía',
            quantity: 1,
            unit_amount: '300.00',
            subtotal: '300.00',
          })
        },
      }),
    )
    renderCheckOut()
    expect(await screen.findByText(/Cargo sugerido: Salida tardía, \$300\.00/)).toBeVisible()
    expect(bodiesTo(api, '/reservaciones/44/cargos')).toHaveLength(0)

    await user.click(screen.getByRole('button', { name: 'Agregar' }))

    await waitFor(() => {
      expect(screen.queryByText(/Cargo sugerido/)).not.toBeInTheDocument()
    })
    expect(bodiesTo(api, '/reservaciones/44/cargos')).toEqual([
      { extra_charge_type_id: 9, quantity: 1, unit_amount: '300.00' },
    ])
    expect(figure('Saldo')).toHaveTextContent('$300.00')
    expect(screen.getByRole('button', { name: 'Confirmar check-out' })).toBeDisabled()
  })

  it('hides the suggestion with «Ignorar» without adding anything', async () => {
    const user = userEvent.setup()
    const api = mockApi(
      checkOutApi({
        statement: () => statementOf(1800, { suggestion: LATE_CHECKOUT }),
      }),
    )
    renderCheckOut()
    await screen.findByText(/Cargo sugerido/)

    await user.click(screen.getByRole('button', { name: 'Ignorar' }))

    expect(screen.queryByText(/Cargo sugerido/)).not.toBeInTheDocument()
    expect(bodiesTo(api, '/reservaciones/44/cargos')).toHaveLength(0)
    expect(screen.getByRole('button', { name: 'Confirmar check-out' })).toBeEnabled()
  })

  it('shows no suggestion when the API sends none', async () => {
    mockApi(checkOutApi())

    renderCheckOut()

    await screen.findByRole('button', { name: 'Confirmar check-out' })
    expect(screen.queryByText(/Cargo sugerido/)).not.toBeInTheDocument()
  })

  it('checks out, goes back to the detail with a confirmation and the reservation finished', async () => {
    const user = userEvent.setup()
    let finished = false
    const api = mockApi(
      checkOutApi({
        statement: () => statementOf(1800),
        onCheckOut: () => {
          finished = true
          return {
            reservation_id: 44,
            status: 'completed',
            dirty_room_ids: [1],
            cleaning_task_room_ids: [1],
          }
        },
      }),
    )
    const router = renderCheckOut()
    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Confirmar check-out' })).toBeEnabled()
    })
    // From now on the detail comes back finished, as the API would answer after invalidating it.
    const original = api.getMockImplementation()
    api.mockImplementation((async (path: string, init?: { method?: string; body?: unknown }) => {
      if (finished && path === '/reservaciones/44') {
        return inHouse({
          status: 'completed',
          allowed_actions: ['rollback_status'],
        })
      }
      return (original as (path: string, init?: unknown) => Promise<unknown>)(path, init)
    }) as never)

    await user.click(screen.getByRole('button', { name: 'Confirmar check-out' }))

    await waitFor(() => {
      expect(router.state.location.pathname).toBe('/reservaciones/44')
    })
    expect(bodiesTo(api, '/reservaciones/44/checkout')).toHaveLength(1)
    expect(
      await screen.findByText(/Check-out completado: la reservación está Finalizada/),
    ).toBeVisible()
    expect(screen.getByText('Finalizada')).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Check-out' })).not.toBeInTheDocument()
  })

  it('shows the 409 balance_due and reads the account again', async () => {
    const user = userEvent.setup()
    let paid = 1800
    const api = mockApi(
      checkOutApi({
        statement: () => statementOf(paid),
        onCheckOut: () => {
          paid = 1500
          throw apiFailure(
            409,
            'balance_due',
            'El saldo debe ser $0.00 para hacer el check-out: cobra el saldo pendiente antes',
            { balance_due: '300.00' },
          )
        },
      }),
    )
    const router = renderCheckOut()
    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Confirmar check-out' })).toBeEnabled()
    })

    await user.click(screen.getByRole('button', { name: 'Confirmar check-out' }))

    expect(await screen.findByText('Falta cobrar el saldo')).toBeVisible()
    expect(screen.getByText(/El saldo debe ser \$0\.00 para hacer el check-out/)).toBeVisible()
    await waitFor(() => {
      expect(figure('Saldo')).toHaveTextContent('$300.00')
    })
    expect(screen.getByRole('button', { name: 'Confirmar check-out' })).toBeDisabled()
    expect(router.state.location.pathname).toBe(CHECK_OUT_URL)
    expect(bodiesTo(api, '/reservaciones/44/checkout')).toHaveLength(1)
  })

  it('shows a generic message when the check-out fails for another reason', async () => {
    const user = userEvent.setup()
    mockApi(
      checkOutApi({
        onCheckOut: () => {
          throw apiFailure(500, 'internal_error', 'Error interno')
        },
      }),
    )
    renderCheckOut()
    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Confirmar check-out' })).toBeEnabled()
    })

    await user.click(screen.getByRole('button', { name: 'Confirmar check-out' }))

    expect(await screen.findByText(/No se pudo hacer el check-out/)).toBeVisible()
  })

  it('does not offer the check-out when the reservation is not in house', async () => {
    mockApi(
      checkOutApi({
        reservation: reservationDetail({
          status: 'confirmed',
          allowed_actions: ['check_in'],
        }),
      }),
    )

    renderCheckOut()

    expect(await screen.findByText('Esta reservación no puede hacer el check-out')).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Confirmar check-out' })).not.toBeInTheDocument()
  })
})
