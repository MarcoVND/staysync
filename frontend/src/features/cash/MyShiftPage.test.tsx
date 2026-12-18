import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { hotelSessionStore } from '../../shared/auth'
import { apiFailure, mockApi, signInAs } from '../../shared/testing/api-test-helpers'
import { renderWithProviders } from '../../shared/testing/render-with-providers'
import { mockMatchMedia } from '../../test/match-media'
import { cashShiftDetail, cashShiftRecord, closedShiftDetail } from './cash-test-helpers'
import { Component as MyShiftPage } from './MyShiftPage'

function shiftApi(options: { shift?: unknown; onClose?: () => unknown } = {}) {
  const { shift = cashShiftRecord(), onClose } = options
  return mockApi((path, init) => {
    if (path === '/caja/turno-actual') return shift
    if (path === '/caja/turnos/5') return cashShiftDetail()
    if (path === '/caja/turnos/5/cerrar' && init?.method === 'POST') return onClose?.()
    if (path === '/locaciones') return [{ id: 1, name: 'Torre Norte' }]
    throw new Error(`Unexpected request ${path}`)
  })
}

function renderPage() {
  return renderWithProviders(<MyShiftPage />, {
    path: '/caja',
    otherRoutes: { '/caja/cortes': <h1>Cortes</h1> },
  })
}

describe('MyShiftPage', () => {
  beforeEach(() => {
    signInAs('receptionist')
    mockMatchMedia(true)
  })
  afterEach(() => {
    vi.restoreAllMocks()
    vi.unstubAllGlobals()
    hotelSessionStore.clear()
  })

  it('lists the payments of the open shift with time, receipt, folio, concept, methods and amount', async () => {
    shiftApi()

    renderPage()

    const table = await screen.findByRole('table', { name: 'Cobros del turno' })
    const [first, second] = within(table).getAllByRole('row').slice(1) as [HTMLElement, HTMLElement]
    expect(within(first).getByText('10:30')).toBeInTheDocument()
    expect(within(first).getByRole('link', { name: 'C-000031' })).toHaveAttribute('href', '/comprobantes/31')
    expect(within(first).getByRole('link', { name: 'R-000044' })).toHaveAttribute('href', '/reservaciones/44')
    expect(within(first).getByText('Anticipo')).toBeInTheDocument()
    expect(within(first).getByText('Efectivo, Transferencia')).toBeInTheDocument()
    expect(within(first).getByText('$500.00')).toBeInTheDocument()
    expect(within(second).getByText('Saldo de hospedaje')).toBeInTheDocument()
    expect(within(second).getByText('Terminal, Efectivo')).toBeInTheDocument()
  })

  it('shows the totals by method, the grand total and the expected cash', async () => {
    shiftApi()

    renderPage()

    const list = await screen.findByLabelText('Totales del turno')
    const read = (label: string) => within(list).getByText(label).nextElementSibling?.textContent
    expect(read('Efectivo')).toBe('$400.00')
    expect(read('Transferencia')).toBe('$200.00')
    expect(read('Terminal')).toBe('$100.00')
    expect(read('Total cobrado')).toBe('$700.00')
    expect(read('Fondo inicial')).toBe('$1,500.00')
    expect(read('Efectivo esperado')).toBe('$1,900.00')
  })

  it('shows the payments as cards on a phone', async () => {
    mockMatchMedia(false)
    shiftApi()

    renderPage()

    const cards = await screen.findByRole('list', { name: 'Cobros del turno' })
    expect(within(cards).getAllByRole('listitem')).toHaveLength(2)
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
  })

  it('computes the difference live: short, over and even', async () => {
    const user = userEvent.setup()
    shiftApi()
    renderPage()
    const counted = await screen.findByLabelText(/Efectivo contado/)

    await user.type(counted, '1850')
    expect(screen.getByText('Faltante $50.00')).toHaveAttribute('data-difference', 'short')

    await user.clear(counted)
    await user.type(counted, '1950.50')
    expect(screen.getByText('Sobrante $50.50')).toHaveAttribute('data-difference', 'over')

    await user.clear(counted)
    await user.type(counted, '1900')
    expect(screen.getByText('Cuadra')).toHaveAttribute('data-difference', 'even')
  })

  it('does not ask for confirmation while the counted cash is wrong', async () => {
    const user = userEvent.setup()
    shiftApi()
    renderPage()

    await user.click(await screen.findByRole('button', { name: 'Cerrar turno' }))

    expect(await screen.findByText('Escribe el efectivo contado')).toBeInTheDocument()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('asks for confirmation and does not close if the user cancels', async () => {
    const user = userEvent.setup()
    const api = shiftApi()
    renderPage()
    await user.type(await screen.findByLabelText(/Efectivo contado/), '1850')

    await user.click(screen.getByRole('button', { name: 'Cerrar turno' }))

    const dialog = await screen.findByRole('dialog', { name: '¿Cerrar el turno?' })
    expect(within(dialog).getByText('$1,900.00')).toBeInTheDocument()
    expect(within(dialog).getByText('$1,850.00')).toBeInTheDocument()
    expect(within(dialog).getByText('Faltante $50.00')).toBeInTheDocument()
    await user.click(within(dialog).getByRole('button', { name: 'Cancelar' }))
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(api.mock.calls.some(([path]) => path.endsWith('/cerrar'))).toBe(false)
  })

  it('closes the shift once confirmed and leaves a printable summary', async () => {
    const user = userEvent.setup()
    const print = vi.fn()
    vi.stubGlobal('print', print)
    const api = shiftApi({ onClose: () => closedShiftDetail() })
    renderPage()
    await user.type(await screen.findByLabelText(/Efectivo contado/), '1850')
    await user.type(screen.getByLabelText('Observaciones'), 'Faltó cambio')
    await user.click(screen.getByRole('button', { name: 'Cerrar turno' }))

    await user.click(
      within(await screen.findByRole('dialog')).getByRole('button', { name: 'Confirmar cierre' }),
    )

    expect(await screen.findByRole('heading', { name: 'Turno cerrado' })).toBeInTheDocument()
    const close = api.mock.calls.find(([path]) => path === '/caja/turnos/5/cerrar')
    expect(close?.[1]).toEqual({
      method: 'POST',
      body: { counted_cash: '1850', notes: 'Faltó cambio' },
    })
    const sheet = screen.getByRole('article', { name: 'Resumen del corte de caja' })
    expect(within(sheet).getByText('Hotel Real del Gorrión')).toBeInTheDocument()
    expect(within(sheet).getByText('Faltante $50.00')).toBeInTheDocument()
    expect(within(sheet).getByText('Observaciones: Faltó cambio')).toBeInTheDocument()
    expect(within(sheet).getByText('C-000031', { exact: false })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Imprimir resumen' }))
    expect(print).toHaveBeenCalledTimes(1)
  })

  it('shows the message of the API next to the counted cash on a 422', async () => {
    const user = userEvent.setup()
    shiftApi({
      onClose: () => {
        throw apiFailure(422, 'validation_error', 'Revisa los datos', {
          counted_cash: ['El efectivo contado no puede ser negativo'],
        })
      },
    })
    renderPage()
    await user.type(await screen.findByLabelText(/Efectivo contado/), '10')
    await user.click(screen.getByRole('button', { name: 'Cerrar turno' }))

    await user.click(
      within(await screen.findByRole('dialog')).getByRole('button', { name: 'Confirmar cierre' }),
    )

    await waitFor(() => {
      expect(screen.getByText('El efectivo contado no puede ser negativo')).toBeInTheDocument()
    })
  })

  it('offers to open a shift when there is none', async () => {
    shiftApi({ shift: null })

    renderPage()

    expect(await screen.findByRole('heading', { name: 'No tienes un turno abierto' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Abrir turno' })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Cerrar turno' })).not.toBeInTheDocument()
  })

  it('links to the history of cuts', async () => {
    shiftApi({ shift: null })

    renderPage()

    expect(await screen.findByRole('link', { name: 'Cortes' })).toHaveAttribute('href', '/caja/cortes')
  })
})
