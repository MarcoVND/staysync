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
import { Destination } from '../availability/Destination'
import type { AvailabilityResponse } from '../availability/availability-api'
import { Component as EditReservationPage } from './EditReservationPage'
import { Component as ReservationDetailPage } from './ReservationDetailPage'
import { reservationDetail } from './reservation-detail-test-helpers'
import { quoteFor, ROOM_101, ROOM_102, roomTakenError } from './reservations-test-helpers'
import type { ModifiedReservation, ReservationDetail, StayChangeQuote } from './reservations-api'

const EDIT_URL = '/reservaciones/44/editar'

/** The stay of the detail fixture: room 101, two nights (10 to 12 March), three people. */
function change(overrides: Partial<StayChangeQuote> = {}): StayChangeQuote {
  const quote = quoteFor([{ room: ROOM_101, guests: 3 }])
  return {
    check_in: '2026-03-10',
    check_out: '2026-03-13',
    nights: 3,
    rooms: quote.rooms,
    deposit_percentage: '50.00',
    previous_total: '1800.00',
    new_total: '2850.00',
    difference: '1050.00',
    previous_deposit_required: '900.00',
    new_deposit_required: '1425.00',
    paid_total: '1000.00',
    deposit_shortfall: '425.00',
    ...overrides,
  }
}

interface Api {
  reservation?: ReservationDetail
  onQuote?: RequestHandler
  onModify?: RequestHandler
}

function editApi({
  reservation = reservationDetail({ allowed_actions: ['modify'] }),
  onQuote,
  onModify,
}: Api = {}) {
  let free = [ROOM_101, ROOM_102]
  const handler: RequestHandler = (path, init) => {
    if (path === '/reservaciones/44' && init?.method === 'PATCH') return onModify?.(path, init)
    if (path === '/reservaciones/44') return reservation
    if (path === '/reservaciones/44/cotizar-cambio') return onQuote?.(path, init)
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

function renderEdit() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const router = createMemoryRouter(
    [
      {
        path: '/reservaciones/:id/editar',
        element: (
          <>
            <Link to="/disponibilidad">Ir a disponibilidad</Link>
            <EditReservationPage />
          </>
        ),
      },
      { path: '/reservaciones/:id', element: <ReservationDetailPage /> },
      { path: '/reservaciones', element: <Destination title="Reservaciones" /> },
      { path: '/huespedes/:id', element: <Destination title="Huésped" /> },
      { path: '/disponibilidad', element: <Destination title="Disponibilidad" /> },
    ],
    { initialEntries: [EDIT_URL] },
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

describe('EditReservationPage', () => {
  beforeEach(() => {
    signInAs('receptionist')
  })
  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  it('opens with the current stay: dates, rooms and people', async () => {
    mockApi(editApi().handler)

    renderEdit()

    expect(
      await screen.findByRole('heading', { name: 'Modificar la reservación R-000044' }),
    ).toBeVisible()
    expect(await screen.findByRole('checkbox', { name: '101', checked: true })).toBeVisible()
    expect(screen.getByRole('checkbox', { name: '102', checked: false })).toBeVisible()
    expect(screen.getByRole('button', { name: 'Llegada y salida' })).toHaveTextContent(
      '10 mar 2026 – 12 mar 2026',
    )
    expect(screen.getByLabelText('Personas en la habitación 101')).toHaveValue(3)
    expect(screen.getByRole('button', { name: 'Cotizar cambio' })).toBeEnabled()
    expect(screen.queryByRole('button', { name: 'Aplicar cambio' })).not.toBeInTheDocument()
  })

  it('asks the availability without counting the own rooms as taken', async () => {
    const api = mockApi(editApi().handler)

    renderEdit()
    await screen.findByRole('checkbox', { name: '101', checked: true })

    const asked = api.mock.calls
      .map(([path]) => String(path))
      .find((path) => path.startsWith('/disponibilidad'))
    expect(asked).toContain('exclude_reservation_id=44')
  })

  it('compares the new stay with the current one before applying it', async () => {
    const user = userEvent.setup()
    mockApi(editApi({ onQuote: () => change() }).handler)
    renderEdit()
    await user.click(await screen.findByRole('checkbox', { name: '102', checked: false }))

    await user.click(screen.getByRole('button', { name: 'Cotizar cambio' }))

    const comparison = await screen.findByText('Comparación del cambio')
    const card = comparison.closest('section, div') as HTMLElement
    expect(card).toBeTruthy()
    expect(screen.getByText('Total anterior').nextSibling).toHaveTextContent('$1,800.00')
    expect(screen.getByText('Nuevo total').nextSibling).toHaveTextContent('$2,850.00')
    expect(screen.getByText('Diferencia').nextSibling).toHaveTextContent('+$1,050.00')
    expect(screen.getByText('Nuevo anticipo').nextSibling).toHaveTextContent('$1,425.00')
    expect(screen.getByText('Pagado hasta ahora').nextSibling).toHaveTextContent('$1,000.00')
    expect(screen.getByText('Falta para cubrir el anticipo').nextSibling).toHaveTextContent(
      '$425.00',
    )
    expect(screen.getByRole('button', { name: 'Aplicar cambio' })).toBeEnabled()
  })

  it('shows a negative difference and no shortfall when the stay costs less', async () => {
    const user = userEvent.setup()
    mockApi(
      editApi({
        onQuote: () =>
          change({ new_total: '900.00', difference: '-900.00', deposit_shortfall: '0.00' }),
      }).handler,
    )
    renderEdit()
    await screen.findByRole('checkbox', { name: '101', checked: true })

    await user.click(screen.getByRole('button', { name: 'Cotizar cambio' }))

    expect((await screen.findByText('Diferencia')).nextSibling).toHaveTextContent('−$900.00')
    expect(screen.queryByText('Falta para cubrir el anticipo')).not.toBeInTheDocument()
  })

  it('sends the new stay when quoting and when applying, then returns to the detail with a notice', async () => {
    const user = userEvent.setup()
    const modified: ModifiedReservation = {
      ...change(),
      status: 'pending_deposit',
      guest_notified: true,
    }
    const api = mockApi(editApi({ onQuote: () => change(), onModify: () => modified }).handler)
    renderEdit()
    await user.click(await screen.findByRole('checkbox', { name: '102', checked: false }))
    await user.click(screen.getByRole('button', { name: 'Cotizar cambio' }))

    await user.click(await screen.findByRole('button', { name: 'Aplicar cambio' }))

    const expected = {
      check_in: '2026-03-10',
      check_out: '2026-03-12',
      rooms: [
        { room_id: 1, guests: 3 },
        { room_id: 2, guests: 1 },
      ],
    }
    expect(requestsTo(api, '/reservaciones/44/cotizar-cambio', 'POST')).toEqual([expected])
    expect(requestsTo(api, '/reservaciones/44', 'PATCH')).toEqual([expected])
    expect(await screen.findByText(/La reservación se modificó\./)).toBeVisible()
    expect(screen.getByText(/Se avisó al huésped por correo\./)).toBeVisible()
    // Leaving to the detail after saving does not ask to confirm.
    expect(
      screen.queryByRole('dialog', { name: '¿Salir sin guardar los cambios?' }),
    ).not.toBeInTheDocument()
  })

  it('says the guest was not emailed when the response says so', async () => {
    const user = userEvent.setup()
    const reservation = reservationDetail({ allowed_actions: ['modify'], guest_email: null })
    const modified: ModifiedReservation = {
      ...change(),
      status: 'pending_deposit',
      guest_notified: false,
    }
    mockApi(editApi({ reservation, onQuote: () => change(), onModify: () => modified }).handler)
    renderEdit()
    expect(
      await screen.findByText(
        'El huésped no tiene correo: no se le avisará del cambio. Avísale por otro medio.',
      ),
    ).toBeVisible()
    await screen.findByRole('checkbox', { name: '101', checked: true })
    await user.click(screen.getByRole('button', { name: 'Cotizar cambio' }))

    await user.click(await screen.findByRole('button', { name: 'Aplicar cambio' }))

    expect(
      await screen.findByText(/El huésped no tiene correo: avísale por otro medio\./),
    ).toBeVisible()
  })

  it('keeps what was captured and flags the room when it was taken first (409)', async () => {
    const user = userEvent.setup()
    const api = editApi({
      onQuote: () => change(),
      onModify: () => {
        api.takeRoom101()
        throw roomTakenError()
      },
    })
    mockApi(api.handler)
    renderEdit()
    await user.click(await screen.findByRole('checkbox', { name: '102', checked: false }))
    await user.click(screen.getByRole('button', { name: 'Cotizar cambio' }))

    await user.click(await screen.findByRole('button', { name: 'Aplicar cambio' }))

    expect(await screen.findByText('Cambió la disponibilidad')).toBeVisible()
    expect(
      await screen.findByText('Ya no está libre para estas fechas. Quítala o cambia las fechas.'),
    ).toBeVisible()
    expect(screen.getByRole('button', { name: 'Llegada y salida' })).toHaveTextContent(
      '10 mar 2026 – 12 mar 2026',
    )
    expect(screen.getByRole('checkbox', { name: '102', checked: true })).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Aplicar cambio' })).not.toBeInTheDocument()
  })

  it('shows the message of the API when the new total is below what was paid (422)', async () => {
    const user = userEvent.setup()
    const message = 'El nuevo total ($900.00) es menor a lo ya pagado ($1,000.00).'
    mockApi(
      editApi({
        onQuote: () => {
          throw apiFailure(422, 'total_below_paid', message)
        },
      }).handler,
    )
    renderEdit()
    await screen.findByRole('checkbox', { name: '101', checked: true })

    await user.click(screen.getByRole('button', { name: 'Cotizar cambio' }))

    expect(await screen.findByText('El nuevo total es menor a lo pagado')).toBeVisible()
    expect(screen.getByText(message)).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Aplicar cambio' })).not.toBeInTheDocument()
  })

  it('discards the comparison as soon as the form changes', async () => {
    const user = userEvent.setup()
    mockApi(editApi({ onQuote: () => change() }).handler)
    renderEdit()
    await screen.findByRole('checkbox', { name: '101', checked: true })
    await user.click(screen.getByRole('button', { name: 'Cotizar cambio' }))
    await screen.findByText('Comparación del cambio')

    await user.click(screen.getByRole('checkbox', { name: '102', checked: false }))

    expect(screen.queryByText('Comparación del cambio')).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Aplicar cambio' })).not.toBeInTheDocument()
  })

  it('says the reservation cannot be modified when its status does not allow it', async () => {
    mockApi(
      editApi({
        reservation: reservationDetail({ status: 'in_house', allowed_actions: ['check_out'] }),
      }).handler,
    )

    renderEdit()

    expect(await screen.findByText('Esta reservación ya no se puede modificar')).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Cotizar cambio' })).not.toBeInTheDocument()
  })

  it('says the reservation does not exist on a 404', async () => {
    mockApi(() => {
      throw apiFailure(404, 'not_found', 'No se encontró el recurso solicitado')
    })

    renderEdit()

    expect(await screen.findByText('No encontramos la reservación')).toBeVisible()
  })

  describe('leaving in the middle', () => {
    it('does not ask when nothing was changed', async () => {
      const user = userEvent.setup()
      mockApi(editApi().handler)
      const router = renderEdit()
      await screen.findByRole('checkbox', { name: '101', checked: true })

      await user.click(screen.getByRole('link', { name: 'Ir a disponibilidad' }))

      await waitFor(() => {
        expect(router.state.location.pathname).toBe('/disponibilidad')
      })
    })

    it('asks to confirm and stays when the receptionist keeps editing', async () => {
      const user = userEvent.setup()
      mockApi(editApi().handler)
      const router = renderEdit()
      await user.click(await screen.findByRole('checkbox', { name: '102', checked: false }))

      await user.click(screen.getByRole('link', { name: 'Ir a disponibilidad' }))
      const dialog = await screen.findByRole('dialog', { name: '¿Salir sin guardar los cambios?' })
      await user.click(within(dialog).getByRole('button', { name: 'Seguir editando' }))

      await waitFor(() => {
        expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
      })
      expect(router.state.location.pathname).toBe(EDIT_URL)
      expect(screen.getByRole('checkbox', { name: '102', checked: true })).toBeVisible()
    })

    it('leaves when the receptionist confirms', async () => {
      const user = userEvent.setup()
      mockApi(editApi().handler)
      const router = renderEdit()
      await user.click(await screen.findByRole('checkbox', { name: '102', checked: false }))

      await user.click(screen.getByRole('link', { name: 'Ir a disponibilidad' }))
      const dialog = await screen.findByRole('dialog', { name: '¿Salir sin guardar los cambios?' })
      await user.click(within(dialog).getByRole('button', { name: 'Salir' }))

      await waitFor(() => {
        expect(router.state.location.pathname).toBe('/disponibilidad')
      })
    })

    it('warns before the tab is closed only while there are changes', async () => {
      const user = userEvent.setup()
      mockApi(editApi().handler)
      renderEdit()
      await screen.findByRole('checkbox', { name: '101', checked: true })
      const pristine = new Event('beforeunload', { cancelable: true })
      window.dispatchEvent(pristine)
      expect(pristine.defaultPrevented).toBe(false)

      await user.click(screen.getByRole('checkbox', { name: '102', checked: false }))

      const dirty = new Event('beforeunload', { cancelable: true })
      window.dispatchEvent(dirty)
      expect(dirty.defaultPrevented).toBe(true)
    })
  })
})
