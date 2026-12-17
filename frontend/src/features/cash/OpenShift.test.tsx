import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { hotelSessionStore } from '../../shared/auth'
import { apiFailure, mockApi, signInAs, type RequestHandler } from '../../shared/testing/api-test-helpers'
import { mockMatchMedia } from '../../test/match-media'
import { cashShiftRecord, renderLayoutAtHome, SHIFT_LOCATIONS } from './cash-test-helpers'

/** A cash API: `current` is what `turno-actual` answers; `onOpen` answers the POST. */
function cashApi(current: unknown, onOpen?: RequestHandler) {
  return mockApi((path, init) => {
    if (path === '/caja/turno-actual') return current
    if (path === '/locaciones') return SHIFT_LOCATIONS
    if (path === '/caja/turnos' && init?.method === 'POST') return onOpen?.(path, init)
    throw new Error(`Unexpected request ${path}`)
  })
}

async function openDialog() {
  await userEvent.click(await screen.findByRole('button', { name: 'Abrir turno' }))
  return await screen.findByRole('dialog', { name: 'Abrir turno' })
}

describe('top bar cash shift', () => {
  beforeEach(() => {
    mockMatchMedia(true)
    signInAs('receptionist')
  })
  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  it('shows «Abrir turno» while the register is closed', async () => {
    cashApi(null)
    renderLayoutAtHome()

    expect(await screen.findByRole('button', { name: 'Abrir turno' })).toBeInTheDocument()
    expect(screen.queryByText(/Turno abierto desde/)).not.toBeInTheDocument()
  })

  it('shows the opening time (hotel zone) and the float of the open shift, without the button', async () => {
    cashApi(cashShiftRecord({ opened_at: '2026-03-01T15:30:00Z', opening_float: '1500.00' }))
    renderLayoutAtHome()

    expect(await screen.findByText('Turno abierto desde 09:30 · fondo $1,500.00')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Abrir turno' })).not.toBeInTheDocument()
  })
})

describe('«Abrir turno» dialog', () => {
  beforeEach(() => {
    mockMatchMedia(true)
    signInAs('receptionist')
  })
  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  it('offers the active locations and asks for the float before sending anything', async () => {
    const api = cashApi(null)
    renderLayoutAtHome()
    const dialog = await openDialog()

    const location = await within(dialog).findByRole('combobox', { name: /Locación/ })
    expect(within(location).getAllByRole('option').map((option) => option.textContent)).toEqual([
      'Elige una locación',
      'Torre Norte',
      'Torre Sur',
    ])
    await userEvent.click(within(dialog).getByRole('button', { name: 'Abrir turno' }))

    expect(await within(dialog).findByText('Elige la locación del turno')).toBeInTheDocument()
    expect(within(dialog).getByText('Escribe el fondo inicial')).toBeInTheDocument()
    expect(api).not.toHaveBeenCalledWith('/caja/turnos', expect.anything())
  })

  it('refuses a negative float', async () => {
    cashApi(null)
    renderLayoutAtHome()
    const dialog = await openDialog()

    await userEvent.selectOptions(await within(dialog).findByRole('combobox', { name: /Locación/ }), '2')
    await userEvent.type(within(dialog).getByRole('textbox', { name: /Fondo inicial/ }), '-5')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Abrir turno' }))

    expect(await within(dialog).findByText('El fondo inicial no puede ser negativo')).toBeInTheDocument()
  })

  it('opens the shift and shows it in the top bar', async () => {
    const created = cashShiftRecord({
      location_id: 2,
      location_name: 'Torre Sur',
      opening_float: '300.50',
      opened_at: '2026-03-01T15:00:00Z',
    })
    let opened = false
    const api = mockApi((path, init) => {
      if (path === '/caja/turno-actual') return opened ? created : null
      if (path === '/locaciones') return SHIFT_LOCATIONS
      if (init?.method === 'POST') {
        opened = true
        return created
      }
      throw new Error(path)
    })
    renderLayoutAtHome()
    const dialog = await openDialog()

    await userEvent.selectOptions(await within(dialog).findByRole('combobox', { name: /Locación/ }), '2')
    await userEvent.type(within(dialog).getByRole('textbox', { name: /Fondo inicial/ }), '300.50')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Abrir turno' }))

    await waitFor(() => {
      expect(api).toHaveBeenCalledWith('/caja/turnos', {
        method: 'POST',
        body: { location_id: 2, opening_float: '300.50' },
      })
    })
    expect(await screen.findByText('Turno abierto desde 09:00 · fondo $300.50')).toBeInTheDocument()
    expect(screen.queryByRole('dialog', { name: 'Abrir turno' })).not.toBeInTheDocument()
  })

  it('shows the message of the API next to the field on a 422', async () => {
    cashApi(null, () => {
      throw apiFailure(422, 'validation_error', 'Los datos enviados no son válidos', {
        location_id: ['La locación está desactivada'],
      })
    })
    renderLayoutAtHome()
    const dialog = await openDialog()

    await userEvent.selectOptions(await within(dialog).findByRole('combobox', { name: /Locación/ }), '1')
    await userEvent.type(within(dialog).getByRole('textbox', { name: /Fondo inicial/ }), '100')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Abrir turno' }))

    expect(await within(dialog).findByText('La locación está desactivada')).toBeInTheDocument()
  })

  it('goes to «Mi turno» when the API says the user already has an open shift (409)', async () => {
    const existing = cashShiftRecord({ opening_float: '800.00' })
    let alreadyOpen = false
    const api = mockApi((path, init) => {
      if (path === '/caja/turno-actual') return alreadyOpen ? existing : null
      if (path === '/locaciones') return SHIFT_LOCATIONS
      if (init?.method === 'POST') {
        alreadyOpen = true
        throw apiFailure(409, 'cash_shift_already_open', 'Ya tienes un turno de caja abierto', {
          shift: existing,
        })
      }
      throw new Error(path)
    })
    renderLayoutAtHome()
    const dialog = await openDialog()

    await userEvent.selectOptions(await within(dialog).findByRole('combobox', { name: /Locación/ }), '1')
    await userEvent.type(within(dialog).getByRole('textbox', { name: /Fondo inicial/ }), '100')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Abrir turno' }))

    expect(await screen.findByRole('heading', { name: 'Mi turno' })).toBeInTheDocument()
    expect(screen.queryByRole('dialog', { name: 'Abrir turno' })).not.toBeInTheDocument()
    expect(await screen.findByText(/Turno abierto desde .* · fondo \$800\.00/)).toBeInTheDocument()
    expect(api).toHaveBeenCalledWith('/caja/turnos', expect.objectContaining({ method: 'POST' }))
  })
})
