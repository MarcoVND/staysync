import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { hotelSessionStore } from '../../shared/auth'
import { mockApi, signInAs } from '../../shared/testing/api-test-helpers'
import { renderWithProviders } from '../../shared/testing/render-with-providers'
import { mockMatchMedia } from '../../test/match-media'
import { cashCut, cashCutPage } from './cash-test-helpers'
import { Component as CashCutsPage } from './CashCutsPage'

const SHORT_CUT = cashCut({
  shift_id: 6,
  user_name: 'Luis Gómez',
  summary: { ...cashCut().summary, counted_cash: '1850.00', cash_difference: '-50.00' },
})
const OVER_CUT = cashCut({
  shift_id: 7,
  summary: { ...cashCut().summary, counted_cash: '1950.00', cash_difference: '50.00' },
})

function cutsApi() {
  return mockApi((path) => {
    if (path === '/locaciones') return [{ id: 1, name: 'Torre Norte' }]
    if (path.startsWith('/usuarios?')) {
      return {
        items: [
          { id: 2, full_name: 'Rosa Pérez', role: 'receptionist' },
          { id: 3, full_name: 'Luis Gómez', role: 'receptionist' },
          { id: 4, full_name: 'Lupe Limpieza', role: 'housekeeping' },
        ],
        total: 3,
        page: 1,
        page_size: 100,
      }
    }
    if (path.startsWith('/caja/turnos?')) return cashCutPage([cashCut(), SHORT_CUT, OVER_CUT])
    throw new Error(`Unexpected request ${path}`)
  })
}

function lastCutsRequest(api: ReturnType<typeof mockApi>): URLSearchParams {
  const paths = api.mock.calls.map(([path]) => path).filter((path) => path.startsWith('/caja/turnos?'))
  return new URLSearchParams((paths[paths.length - 1] as string).split('?')[1])
}

function renderPage() {
  return renderWithProviders(<CashCutsPage />, { path: '/caja/cortes' })
}

describe('CashCutsPage', () => {
  afterEach(() => {
    vi.restoreAllMocks()
    vi.unstubAllGlobals()
    hotelSessionStore.clear()
  })

  describe('for the manager on a computer', () => {
    beforeEach(() => {
      signInAs('manager')
      mockMatchMedia(true)
    })

    it('lists the cuts with who made them and marks only the shortfalls in red', async () => {
      cutsApi()

      renderPage()

      const table = await screen.findByRole('table', { name: 'Cortes de caja' })
      const rows = within(table).getAllByRole('row').slice(1)
      expect(rows).toHaveLength(3)
      expect(within(rows[0] as HTMLElement).getByText('Rosa Pérez')).toBeInTheDocument()
      expect(within(rows[0] as HTMLElement).getByText('Cuadra')).toHaveAttribute('data-difference', 'even')
      const shortfall = within(rows[1] as HTMLElement).getByText('Faltante $50.00')
      expect(shortfall).toHaveAttribute('data-difference', 'short')
      expect(rows[1]?.className).toContain('shortfall')
      expect(rows[0]?.className).not.toContain('shortfall')
      expect(rows[2]?.className).not.toContain('shortfall')
      expect(within(rows[2] as HTMLElement).getByText('Sobrante $50.00')).toHaveAttribute(
        'data-difference',
        'over',
      )
    })

    it('shows the filters and sends them to the API', async () => {
      const user = userEvent.setup()
      const api = cutsApi()
      renderPage()
      const filters = await screen.findByRole('search', { name: 'Filtros de cortes' })
      await waitFor(() => {
        expect(within(filters).getByRole('option', { name: 'Rosa Pérez' })).toBeInTheDocument()
      })
      expect(within(filters).queryByRole('option', { name: 'Lupe Limpieza' })).not.toBeInTheDocument()

      await user.selectOptions(within(filters).getByLabelText('Recepcionista'), '3')
      await user.selectOptions(within(filters).getByLabelText('Locación'), '1')
      await user.type(within(filters).getByLabelText('Cerrados desde'), '2026-03-01')
      await user.type(within(filters).getByLabelText('Cerrados hasta'), '2026-03-31')

      await waitFor(() => {
        const request = lastCutsRequest(api)
        expect(request.get('user_id')).toBe('3')
        expect(request.get('location_id')).toBe('1')
        expect(request.get('from')).toBe('2026-03-01')
        expect(request.get('to')).toBe('2026-03-31')
      })
    })
  })

  describe('for the receptionist', () => {
    beforeEach(() => {
      signInAs('receptionist')
      mockMatchMedia(true)
    })

    it('has no filters, no cashier column and does not ask for the users', async () => {
      const api = cutsApi()

      renderPage()

      const table = await screen.findByRole('table', { name: 'Cortes de caja' })
      expect(screen.queryByRole('search')).not.toBeInTheDocument()
      expect(within(table).queryByRole('columnheader', { name: 'Recepcionista' })).not.toBeInTheDocument()
      expect(api.mock.calls.some(([path]) => path.startsWith('/usuarios'))).toBe(false)
      expect(lastCutsRequest(api).has('user_id')).toBe(false)
      expect(within(table).getByText('Faltante $50.00')).toHaveAttribute('data-difference', 'short')
    })
  })

  describe('on a phone', () => {
    beforeEach(() => {
      signInAs('manager')
      mockMatchMedia(false)
    })

    it('shows each cut as a card, the shortfall in red', async () => {
      cutsApi()

      renderPage()

      const cards = await screen.findByRole('list', { name: 'Cortes de caja' })
      const items = within(cards).getAllByRole('listitem')
      expect(items).toHaveLength(3)
      expect(within(items[1] as HTMLElement).getByText('Faltante $50.00')).toHaveAttribute(
        'data-difference',
        'short',
      )
      expect(items[1]?.querySelector('article')?.className).toContain('shortfall')
      expect(screen.queryByRole('table')).not.toBeInTheDocument()
    })
  })

  it('says there are no cuts yet', async () => {
    signInAs('receptionist')
    mockMatchMedia(true)
    mockApi((path) => {
      if (path.startsWith('/caja/turnos?')) return cashCutPage([])
      throw new Error(`Unexpected request ${path}`)
    })

    renderPage()

    expect(await screen.findByRole('heading', { name: 'Aún no hay cortes' })).toBeInTheDocument()
  })
})
