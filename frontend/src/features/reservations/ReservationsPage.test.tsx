import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { hotelSessionStore } from '../../shared/auth'
import { apiFailure, mockApi, signInAs } from '../../shared/testing/api-test-helpers'
import { mockMatchMedia } from '../../test/match-media'
import {
  renderReservationsList,
  reservationPage,
  reservationSummary,
} from './reservations-list-test-helpers'

const LOCATIONS = [
  { id: 1, name: 'Centro' },
  { id: 2, name: 'Torre Norte' },
]

function listApi(page = reservationPage([reservationSummary()])) {
  return mockApi((path) => {
    if (path === '/locaciones') return LOCATIONS
    if (path.startsWith('/reservaciones?')) return page
    throw new Error(`Unexpected request ${path}`)
  })
}

function listRequests(api: ReturnType<typeof mockApi>): URLSearchParams[] {
  return api.mock.calls
    .map(([path]) => path)
    .filter((path) => path.startsWith('/reservaciones?'))
    .map((path) => new URLSearchParams(path.split('?')[1]))
}

function lastListRequest(api: ReturnType<typeof mockApi>): URLSearchParams {
  const requests = listRequests(api)
  return requests[requests.length - 1] as URLSearchParams
}

describe('ReservationsPage', () => {
  beforeEach(() => {
    signInAs('receptionist')
  })
  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  describe('on a computer', () => {
    beforeEach(() => {
      mockMatchMedia(true)
    })

    it('lists each reservation with folio, guest, status, stay, rooms, total, paid and balance', async () => {
      listApi()

      renderReservationsList()

      const table = await screen.findByRole('table', { name: 'Reservaciones' })
      const row = within(table).getAllByRole('row')[1] as HTMLElement
      expect(within(row).getByRole('link', { name: 'R-000044' })).toHaveAttribute(
        'href',
        '/reservaciones/44',
      )
      expect(within(row).getByText('José Muñoz')).toBeVisible()
      expect(within(row).getByText('Pendiente de anticipo')).toBeVisible()
      expect(within(row).getByText('101, 102')).toBeVisible()
      expect(within(row).getByText('$2,400.00')).toBeVisible()
      expect(within(row).getByText('$500.00')).toBeVisible()
      expect(within(row).getByText('$1,900.00')).toBeVisible()
    })

    it('opens with the filters of the URL and sends them to the API', async () => {
      const api = listApi()

      renderReservationsList(
        '?estado=confirmed&estado=in_house&desde=2026-03-01&hasta=2026-03-31&locacion=2&q=jose&pagina=2',
      )

      await screen.findByRole('table', { name: 'Reservaciones' })
      const request = lastListRequest(api)
      expect(request.getAll('status')).toEqual(['confirmed', 'in_house'])
      expect(request.get('date_from')).toBe('2026-03-01')
      expect(request.get('date_to')).toBe('2026-03-31')
      expect(request.get('location_id')).toBe('2')
      expect(request.get('q')).toBe('jose')
      expect(request.get('page')).toBe('2')
      expect(screen.getByRole('checkbox', { name: 'Confirmada' })).toBeChecked()
      expect(screen.getByRole('checkbox', { name: 'En estancia' })).toBeChecked()
      expect(screen.getByRole('checkbox', { name: 'Cancelada' })).not.toBeChecked()
      expect(screen.getByRole('searchbox', { name: /Buscar/ })).toHaveValue('jose')
      expect(await screen.findByRole('combobox', { name: 'Locación' })).toHaveValue('2')
    })

    it('keeps the filters in the URL as the user chooses them', async () => {
      const user = userEvent.setup()
      const api = listApi()
      renderReservationsList('?pagina=3')
      await screen.findByRole('table', { name: 'Reservaciones' })

      await user.click(screen.getByRole('checkbox', { name: 'Cancelada' }))

      // Changing a filter goes back to the first page.
      await waitFor(() => {
        expect(screen.getByTestId('url')).toHaveTextContent('/reservaciones?estado=cancelled')
      })
      await waitFor(() => {
        expect(lastListRequest(api).getAll('status')).toEqual(['cancelled'])
      })
      expect(lastListRequest(api).get('page')).toBe('1')

      await user.type(screen.getByLabelText('Estancia desde'), '2026-03-05')
      await waitFor(() => {
        expect(screen.getByTestId('url')).toHaveTextContent('desde=2026-03-05')
      })
    })

    it('searches by folio or guest after a pause and puts it in the URL', async () => {
      const user = userEvent.setup()
      const api = listApi()
      renderReservationsList()
      await screen.findByRole('table', { name: 'Reservaciones' })

      await user.type(screen.getByRole('searchbox', { name: /Buscar/ }), 'muñoz')

      await waitFor(() => {
        expect(screen.getByTestId('url')).toHaveTextContent('q=mu%C3%B1oz')
      })
      await waitFor(() => {
        expect(lastListRequest(api).get('q')).toBe('muñoz')
      })
    })

    it('clears every filter', async () => {
      const user = userEvent.setup()
      listApi()
      renderReservationsList('?estado=confirmed&q=jose')
      await screen.findByRole('table', { name: 'Reservaciones' })

      await user.click(screen.getByRole('button', { name: 'Limpiar filtros' }))

      await waitFor(() => {
        expect(screen.getByTestId('url')).toHaveTextContent(/^\/reservaciones$/)
      })
      expect(screen.getByRole('searchbox', { name: /Buscar/ })).toHaveValue('')
      expect(screen.getByRole('checkbox', { name: 'Confirmada' })).not.toBeChecked()
    })

    it('paginates through the URL', async () => {
      const user = userEvent.setup()
      const api = listApi(reservationPage([reservationSummary()], { total: 35 }))
      renderReservationsList()
      await screen.findByRole('table', { name: 'Reservaciones' })

      await user.click(screen.getByRole('button', { name: /Siguiente/ }))

      await waitFor(() => {
        expect(screen.getByTestId('url')).toHaveTextContent('pagina=2')
      })
      expect(lastListRequest(api).get('page')).toBe('2')
    })

    it('says so when no reservation matches the filters', async () => {
      listApi(reservationPage([]))

      renderReservationsList('?estado=no_show')

      expect(await screen.findByText('Ninguna reservación coincide con los filtros')).toBeVisible()
    })

    it('offers to retry when the list cannot load', async () => {
      mockApi((path) => {
        if (path === '/locaciones') return LOCATIONS
        throw apiFailure(500, 'internal_error', 'Error')
      })

      renderReservationsList()

      expect(await screen.findByRole('button', { name: 'Reintentar' })).toBeVisible()
    })
  })

  describe('on a phone', () => {
    beforeEach(() => {
      mockMatchMedia(false)
    })

    it('shows cards instead of a table, each one linking to the reservation', async () => {
      listApi(
        reservationPage([
          reservationSummary(),
          reservationSummary({ id: 45, folio: 'R-000045', guest_name: 'Lucía Pérez', status: 'confirmed' }),
        ]),
      )

      renderReservationsList()

      const cards = await screen.findByRole('list', { name: 'Reservaciones' })
      expect(screen.queryByRole('table')).not.toBeInTheDocument()
      const [first, second] = within(cards).getAllByRole('listitem') as [HTMLElement, HTMLElement]
      expect(within(first).getByRole('link', { name: 'R-000044' })).toHaveAttribute(
        'href',
        '/reservaciones/44',
      )
      expect(within(first).getByText('José Muñoz')).toBeVisible()
      expect(within(first).getByText('Pendiente de anticipo')).toBeVisible()
      expect(within(first).getByText('$1,900.00')).toBeVisible()
      expect(within(second).getByText('Confirmada')).toBeVisible()
    })
  })
})
