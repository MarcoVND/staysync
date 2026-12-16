import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { hotelSessionStore } from '../../shared/auth'
import { apiFailure, mockApi, signInAs } from '../../shared/testing/api-test-helpers'
import { Component as GuestsPage } from './GuestsPage'
import { guest, renderGuestScreen } from './guests-test-helpers'

const JOSE = guest()
const LUCIA = guest({ id: 10, full_name: 'Lucía Pérez', phone: '5559876543', email: null, origin: null })

function requestedPaths(api: ReturnType<typeof mockApi>): string[] {
  return api.mock.calls.map(([path]) => String(path))
}

describe('GuestsPage', () => {
  beforeEach(() => {
    signInAs('receptionist')
  })
  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  it('lists the guests with their phone, email and origin, and links each one to their page', async () => {
    mockApi(() => [JOSE, LUCIA])

    renderGuestScreen(<GuestsPage />, '/huespedes')

    await screen.findByRole('link', { name: 'José Muñoz' })
    const table = screen.getByRole('table', { name: 'Huéspedes' })
    expect(within(table).getByRole('link', { name: 'José Muñoz' })).toHaveAttribute('href', '/huespedes/9')
    expect(within(table).getByText('5512345678')).toBeVisible()
    expect(within(table).getByText('jose@correo.mx')).toBeVisible()
    expect(within(table).getAllByText('—')).toHaveLength(2) // Lucía has no email and no origin
  })

  it('searches while typing and sends the text as it is written (the API ignores case and accents)', async () => {
    const user = userEvent.setup()
    const api = mockApi((path) => (path.includes('q=') ? [JOSE] : [JOSE, LUCIA]))
    renderGuestScreen(<GuestsPage />, '/huespedes')
    await screen.findByRole('link', { name: 'Lucía Pérez' })

    await user.type(screen.getByLabelText('Buscar huésped'), 'JOSÉ muñoz')

    await vi.waitFor(() => {
      expect(requestedPaths(api)).toContain('/huespedes?q=JOS%C3%89+mu%C3%B1oz')
    })
    await vi.waitFor(() => {
      expect(screen.queryByRole('link', { name: 'Lucía Pérez' })).not.toBeInTheDocument()
    })
  })

  it('says so when there are no guests or no match', async () => {
    const user = userEvent.setup()
    mockApi(() => [])
    renderGuestScreen(<GuestsPage />, '/huespedes')
    expect(await screen.findByText('Aún no hay huéspedes')).toBeVisible()

    await user.type(screen.getByLabelText('Buscar huésped'), 'nadie')

    expect(await screen.findByText('No encontramos huéspedes')).toBeVisible()
  })

  it('offers to retry when the list cannot be loaded', async () => {
    mockApi(() => {
      throw apiFailure(500, 'internal_error', 'Error')
    })

    renderGuestScreen(<GuestsPage />, '/huespedes')

    expect(await screen.findByText('No se pudo cargar la información')).toBeVisible()
  })
})
