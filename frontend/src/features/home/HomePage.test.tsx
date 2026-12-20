import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import {
  DEFAULT_SHELL_DATA,
  ShellDataContext,
  type ShellData,
} from '../../app/layouts/shell-data'
import { hotelSessionStore } from '../../shared/auth'
import { ToastProvider } from '../../shared/design-system'
import { apiFailure, mockApi, signInAs } from '../../shared/testing/api-test-helpers'
import { UrlProbe } from '../../shared/testing/UrlProbe'
import { mockMatchMedia } from '../../test/match-media'
import { dailyPanelQueryKeys, type DailyPanel, type PanelReservation } from './daily-panel-api'
import { Component as HomePage } from './HomePage'
import { FALLBACK_POLLING_INTERVAL_MS as DAILY_PANEL_REFETCH_INTERVAL_MS } from '../../shared/realtime'

function panelReservation(overrides: Partial<PanelReservation> = {}): PanelReservation {
  return {
    id: 7,
    folio: 'R-0007',
    status: 'confirmed',
    guest_name: 'Lucía Pérez',
    room_codes: ['101'],
    guests_count: 2,
    check_in_date: '2026-03-10',
    check_out_date: '2026-03-12',
    balance_due: '0.00',
    hold_expires_at: null,
    ...overrides,
  }
}

function dailyPanel(overrides: Partial<DailyPanel> = {}): DailyPanel {
  return {
    date: '2026-03-10',
    arrivals: [],
    departures: [],
    expiring_holds: [],
    overdue_arrivals: [],
    room_status_counts: [
      { status: 'available', count: 5 },
      { status: 'occupied', count: 3 },
      { status: 'dirty', count: 2 },
      { status: 'cleaning', count: 1 },
      { status: 'out_of_service', count: 0 },
    ],
    my_cash_shift: null,
    ...overrides,
  }
}

function panelApi(panel: DailyPanel | ((path: string) => DailyPanel) = dailyPanel()) {
  return mockApi((path) => {
    if (path.startsWith('/panel-del-dia')) return typeof panel === 'function' ? panel(path) : panel
    throw new Error(`Unexpected request ${path}`)
  })
}

function panelRequests(api: ReturnType<typeof mockApi>): string[] {
  return api.mock.calls.map(([path]) => path).filter((path) => path.startsWith('/panel-del-dia'))
}

function renderHome(shellData: Partial<ShellData> = {}) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const tree = (data: Partial<ShellData>) => (
    <ShellDataContext value={{ ...DEFAULT_SHELL_DATA, ...data }}>
      <QueryClientProvider client={queryClient}>
        <ToastProvider>
          <MemoryRouter initialEntries={['/']}>
            <Routes>
              <Route path="/" element={<HomePage />} />
              <Route path="/reservaciones/:id" element={<h1>Detalle</h1>} />
              <Route path="/caja" element={<h1>Caja</h1>} />
              <Route
                path="/habitaciones"
                element={
                  <>
                    <h1>Tablero</h1>
                    <UrlProbe />
                  </>
                }
              />
            </Routes>
          </MemoryRouter>
        </ToastProvider>
      </QueryClientProvider>
    </ShellDataContext>
  )
  const view = render(tree(shellData))
  return {
    queryClient,
    selectLocation: (selectedLocationId: number | null) => {
      view.rerender(tree({ ...shellData, selectedLocationId }))
    },
  }
}

describe('HomePage (daily panel)', () => {
  beforeEach(() => {
    signInAs('receptionist')
    mockMatchMedia(true)
  })
  afterEach(() => {
    vi.restoreAllMocks()
    vi.unstubAllGlobals()
    vi.useRealTimers()
    hotelSessionStore.clear()
  })

  it('shows the arrivals of today with their guest, rooms, people, status and balance', async () => {
    panelApi(
      dailyPanel({
        arrivals: [panelReservation({ balance_due: '1200.50', guests_count: 3, room_codes: ['101', '102'] })],
      }),
    )

    renderHome()

    const arrivals = within(await screen.findByRole('region', { name: 'Llegadas de hoy' }))
    expect(arrivals.getByText('Lucía Pérez')).toBeInTheDocument()
    expect(arrivals.getByText('Confirmada')).toBeInTheDocument()
    expect(arrivals.getByText(/Hab\. 101, 102 · 3 personas/)).toBeInTheDocument()
    expect(arrivals.getByText(/Saldo/)).toHaveTextContent('$1,200.50')
    expect(screen.getByRole('heading', { level: 1, name: 'Inicio' })).toBeInTheDocument()
    expect(screen.getByText(/Hoy, 10 mar 2026/)).toBeInTheDocument()
  })

  it('shows the departures with what each guest still owes', async () => {
    panelApi(
      dailyPanel({
        departures: [panelReservation({ id: 8, folio: 'R-0008', status: 'in_house', balance_due: '900.00' })],
      }),
    )

    renderHome()

    const departures = within(await screen.findByRole('region', { name: 'Salidas de hoy' }))
    expect(departures.getByText('En estancia')).toBeInTheDocument()
    expect(departures.getByText(/Saldo/)).toHaveTextContent('$900.00')
  })

  it('shows the holds about to expire with the time left, and the late arrivals with their day', async () => {
    const endsSoon = new Date(Date.now() + 90 * 60 * 1000).toISOString()
    panelApi(
      dailyPanel({
        expiring_holds: [
          panelReservation({ id: 9, folio: 'R-0009', status: 'pending_deposit', hold_expires_at: endsSoon }),
        ],
        overdue_arrivals: [
          panelReservation({ id: 10, folio: 'R-0010', check_in_date: '2026-03-08', check_out_date: '2026-03-11' }),
        ],
      }),
    )

    renderHome()

    const holds = within(await screen.findByRole('region', { name: 'Apartados por vencer' }))
    expect(holds.getByText('Pendiente de anticipo')).toBeInTheDocument()
    expect(holds.getByText(/Vence en 1 h \d+ min/)).toBeInTheDocument()
    const overdue = within(screen.getByRole('region', { name: 'Llegadas atrasadas' }))
    expect(overdue.getByText('Debía llegar el 8 mar 2026')).toBeInTheDocument()
  })

  it('says «Vencido» for a hold whose time is over', async () => {
    panelApi(
      dailyPanel({
        expiring_holds: [
          panelReservation({
            status: 'pending_deposit',
            hold_expires_at: new Date(Date.now() - 60_000).toISOString(),
          }),
        ],
      }),
    )

    renderHome()

    expect(await screen.findByText('Vencido')).toBeInTheDocument()
  })

  it('shows how many rooms are in each state', async () => {
    panelApi()

    renderHome()

    const rooms = within(await screen.findByRole('list', { name: 'Habitaciones por estado' }))
    const counts = rooms.getAllByRole('listitem').map((item) => item.textContent)
    expect(counts).toEqual([
      'Disponible5',
      'Ocupada3',
      'Sucia2',
      'En limpieza1',
      'Fuera de servicio0',
    ])
  })

  it('links each count to the room board filtered by that state', async () => {
    panelApi()
    renderHome()

    const rooms = within(await screen.findByRole('list', { name: 'Habitaciones por estado' }))

    expect(rooms.getAllByRole('link').map((link) => link.getAttribute('href'))).toEqual([
      '/habitaciones?estado=available',
      '/habitaciones?estado=occupied',
      '/habitaciones?estado=dirty',
      '/habitaciones?estado=cleaning',
      '/habitaciones?estado=out_of_service',
    ])
    expect(rooms.getByRole('link', { name: /Sucia: 2 habitaciones/ })).toBeInTheDocument()
    expect(rooms.getByRole('link', { name: /En limpieza: 1 habitación\./ })).toBeInTheDocument()

    await userEvent.setup().click(rooms.getByRole('link', { name: /Sucia/ }))

    expect(await screen.findByRole('heading', { name: 'Tablero' })).toBeInTheDocument()
    expect(screen.getByTestId('url')).toHaveTextContent('/habitaciones?estado=dirty')
  })

  it('shows the open shift of the user with the cash expected and the total collected', async () => {
    panelApi(
      dailyPanel({
        my_cash_shift: {
          id: 4,
          location_id: 1,
          location_name: 'Centro',
          opened_at: '2026-03-10T14:00:00Z',
          expected_cash: '1800.00',
          total_collected: '2450.00',
        },
      }),
    )

    renderHome()

    const shift = within(await screen.findByRole('region', { name: 'Mi turno de caja' }))
    expect(shift.getByText(/Abierto desde 10 mar 2026, 08:00 · Centro/)).toBeInTheDocument()
    expect(shift.getByText('$1,800.00')).toBeInTheDocument()
    expect(shift.getByText('$2,450.00')).toBeInTheDocument()
    expect(shift.getByRole('link', { name: 'Ir a mi turno' })).toHaveAttribute('href', '/caja')
  })

  it('invites to open the shift when the user has none', async () => {
    panelApi()

    renderHome()

    const shift = within(await screen.findByRole('region', { name: 'Mi turno de caja' }))
    expect(shift.getByText('No tienes un turno abierto.')).toBeInTheDocument()
    expect(shift.getByRole('link', { name: 'Abrir turno en caja' })).toHaveAttribute('href', '/caja')
  })

  it('has an empty message in every section without data', async () => {
    panelApi(
      dailyPanel({
        room_status_counts: dailyPanel().room_status_counts.map((entry) => ({ ...entry, count: 0 })),
      }),
    )

    renderHome()

    expect(await screen.findByText('No hay llegadas para hoy.')).toBeInTheDocument()
    expect(screen.getByText('No hay salidas para hoy.')).toBeInTheDocument()
    expect(screen.getByText('Ningún apartado vence pronto.')).toBeInTheDocument()
    expect(screen.getByText('No hay llegadas atrasadas.')).toBeInTheDocument()
    expect(screen.getByText('Aún no hay habitaciones registradas en esta locación.')).toBeInTheDocument()
    expect(screen.getByText('No tienes un turno abierto.')).toBeInTheDocument()
  })

  it('links every reservation to its detail and offers check-in and check-out where they apply', async () => {
    panelApi(
      dailyPanel({
        arrivals: [
          panelReservation({ id: 1, folio: 'R-0001' }),
          panelReservation({ id: 2, folio: 'R-0002', status: 'pending_deposit' }),
        ],
        departures: [panelReservation({ id: 3, folio: 'R-0003', status: 'in_house' })],
        overdue_arrivals: [panelReservation({ id: 4, folio: 'R-0004' })],
        expiring_holds: [panelReservation({ id: 5, folio: 'R-0005', status: 'pending_deposit' })],
      }),
    )

    renderHome()

    expect(await screen.findByRole('link', { name: 'R-0001' })).toHaveAttribute('href', '/reservaciones/1')
    expect(screen.getByRole('link', { name: 'R-0002' })).toHaveAttribute('href', '/reservaciones/2')
    expect(screen.getByRole('link', { name: 'R-0003' })).toHaveAttribute('href', '/reservaciones/3')
    expect(screen.getByRole('link', { name: 'R-0004' })).toHaveAttribute('href', '/reservaciones/4')
    expect(screen.getByRole('link', { name: 'R-0005' })).toHaveAttribute('href', '/reservaciones/5')
    expect(screen.getByRole('link', { name: 'Check-in de R-0001' })).toHaveAttribute(
      'href',
      '/reservaciones/1/check-in',
    )
    expect(screen.getByRole('link', { name: 'Check-in de R-0004' })).toHaveAttribute(
      'href',
      '/reservaciones/4/check-in',
    )
    expect(screen.getByRole('link', { name: 'Check-out de R-0003' })).toHaveAttribute(
      'href',
      '/reservaciones/3/check-out',
    )
    // A reservation without its deposit cannot check in yet; a hold only opens its detail.
    expect(screen.queryByRole('link', { name: 'Check-in de R-0002' })).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Check-in de R-0005' })).not.toBeInTheDocument()
  })

  it('opens the reservation when its folio is clicked', async () => {
    panelApi(dailyPanel({ arrivals: [panelReservation({ id: 1, folio: 'R-0001' })] }))
    renderHome()

    await userEvent.click(await screen.findByRole('link', { name: 'R-0001' }))

    expect(await screen.findByRole('heading', { name: 'Detalle' })).toBeInTheDocument()
  })

  it('asks for every location at first and again for the one the top bar selects', async () => {
    const api = panelApi((path) =>
      path.includes('location_id=2')
        ? dailyPanel({ arrivals: [panelReservation({ folio: 'R-NORTE' })] })
        : dailyPanel({ arrivals: [panelReservation({ folio: 'R-TODAS' })] }),
    )
    const { selectLocation } = renderHome()
    expect(await screen.findByRole('link', { name: 'R-TODAS' })).toBeInTheDocument()
    expect(panelRequests(api)).toEqual(['/panel-del-dia'])

    selectLocation(2)

    expect(await screen.findByRole('link', { name: 'R-NORTE' })).toBeInTheDocument()
    expect(panelRequests(api)).toEqual(['/panel-del-dia', '/panel-del-dia?location_id=2'])
  })

  it('polls every 30 seconds and when the window gets the focus again', async () => {
    panelApi()
    const { queryClient } = renderHome()
    await screen.findByRole('region', { name: 'Llegadas de hoy' })

    const query = queryClient.getQueryCache().find({ queryKey: dailyPanelQueryKeys.forLocation(null) })
    expect(query?.observers[0]?.options.refetchInterval).toBe(DAILY_PANEL_REFETCH_INTERVAL_MS)
    expect(DAILY_PANEL_REFETCH_INTERVAL_MS).toBe(30_000)
    expect(query?.observers[0]?.options.refetchOnWindowFocus).toBe(true)
  })

  it('asks the API again once the polling interval passes', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const api = panelApi()
    renderHome()
    await screen.findByRole('region', { name: 'Llegadas de hoy' })
    expect(panelRequests(api)).toHaveLength(1)

    await act(async () => {
      await vi.advanceTimersByTimeAsync(DAILY_PANEL_REFETCH_INTERVAL_MS)
    })

    await waitFor(() => {
      expect(panelRequests(api).length).toBeGreaterThanOrEqual(2)
    })
  })

  it('keeps the data on screen when a refresh fails', async () => {
    let fail = false
    mockApi(() => {
      if (fail) throw apiFailure(500, 'internal_error', 'Error')
      return dailyPanel({ arrivals: [panelReservation({ folio: 'R-0001' })] })
    })
    const { queryClient } = renderHome()
    expect(await screen.findByRole('link', { name: 'R-0001' })).toBeInTheDocument()

    fail = true
    await act(async () => {
      await queryClient.refetchQueries({ queryKey: dailyPanelQueryKeys.all })
    })

    expect(screen.getByRole('link', { name: 'R-0001' })).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('shows an error with a retry when the first load fails', async () => {
    let fail = true
    const api = mockApi(() => {
      if (fail) throw apiFailure(500, 'internal_error', 'Error')
      return dailyPanel()
    })
    renderHome()

    expect(await screen.findByRole('alert')).toHaveTextContent('No pudimos cargar el panel del día')
    fail = false
    await userEvent.click(screen.getByRole('button', { name: 'Reintentar' }))

    expect(await screen.findByRole('region', { name: 'Llegadas de hoy' })).toBeInTheDocument()
    expect(api).toHaveBeenCalledTimes(2)
  })

  it('does not offer check-in, check-out or the cash register to a role without those modules', async () => {
    hotelSessionStore.clear()
    signInAs('housekeeping')
    panelApi(dailyPanel({ arrivals: [panelReservation()], departures: [panelReservation({ id: 8, folio: 'R-0008' })] }))

    renderHome()

    expect(await screen.findByRole('link', { name: 'R-0007' })).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /Check-in|Check-out/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /turno/i })).not.toBeInTheDocument()
  })
})
