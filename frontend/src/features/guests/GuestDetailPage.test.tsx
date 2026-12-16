import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { hotelSessionStore } from '../../shared/auth'
import { apiFailure, mockApi, signInAs } from '../../shared/testing/api-test-helpers'
import { Component as GuestDetailPage, GUEST_UPDATED_MESSAGE } from './GuestDetailPage'
import { guestDetail, guestReservation, renderGuestScreen } from './guests-test-helpers'

function renderDetail() {
  return renderGuestScreen(<GuestDetailPage />, '/huespedes/9', '/huespedes/:id')
}

describe('GuestDetailPage', () => {
  beforeEach(() => {
    signInAs('receptionist')
  })
  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  it('shows the data of the guest and the history of their reservations', async () => {
    mockApi(() =>
      guestDetail({
        reservations: [
          guestReservation(),
          guestReservation({
            reservation_id: 30,
            folio: 'R-000030',
            status: 'completed',
            check_in: '2025-12-01',
            check_out: '2025-12-03',
            room_codes: ['205'],
          }),
        ],
      }),
    )

    renderDetail()

    expect(await screen.findByRole('heading', { name: 'José Muñoz' })).toBeVisible()
    expect(screen.getByLabelText(/Teléfono/)).toHaveValue('5512345678')
    const history = screen.getByRole('table', { name: 'Historial de reservaciones del huésped' })
    const rows = within(history).getAllByRole('row').slice(1)
    expect(rows).toHaveLength(2)
    const [newest, oldest] = rows as [HTMLElement, HTMLElement]
    expect(within(newest).getByRole('link', { name: 'R-000044' })).toHaveAttribute('href', '/reservaciones/44')
    expect(within(newest).getByText('Pendiente de anticipo')).toBeVisible()
    expect(within(newest).getByText('10 mar 2026 – 13 mar 2026')).toBeVisible()
    expect(within(newest).getByText('101, 102')).toBeVisible()
    expect(within(oldest).getByText('Finalizada')).toBeVisible()
  })

  it('says so when the guest has no reservations', async () => {
    mockApi(() => guestDetail({ reservations: [] }))

    renderDetail()

    expect(await screen.findByText('Sin reservaciones')).toBeVisible()
  })

  it('corrects the data and clears the optional fields with null', async () => {
    const user = userEvent.setup()
    const api = mockApi((_path, init) => (init?.method === 'PATCH' ? guestDetail() : guestDetail()))
    renderDetail()
    const phone = await screen.findByLabelText(/Teléfono/)

    await user.clear(phone)
    await user.type(phone, '55 0000 1111')
    await user.clear(screen.getByLabelText('Correo electrónico'))
    await user.click(screen.getByRole('button', { name: 'Guardar cambios' }))

    expect(await screen.findByText(GUEST_UPDATED_MESSAGE)).toBeVisible()
    const patch = api.mock.calls.find(([, init]) => (init as { method?: string } | undefined)?.method === 'PATCH')
    expect(patch?.[0]).toBe('/huespedes/9')
    expect(patch?.[1]).toMatchObject({
      body: {
        full_name: 'José Muñoz',
        phone: '55 0000 1111',
        email: null,
        origin: 'Puebla',
        notes: null,
      },
    })
  })

  it('validates before saving and shows the messages of the API next to their field', async () => {
    const user = userEvent.setup()
    mockApi((_path, init) => {
      if (init?.method === 'PATCH') {
        throw apiFailure(422, 'validation_error', 'Los datos enviados no son válidos', {
          phone: ['El teléfono debe tener al menos 7 dígitos'],
        })
      }
      return guestDetail()
    })
    renderDetail()
    const name = await screen.findByLabelText(/Nombre completo/)

    await user.clear(name)
    await user.click(screen.getByRole('button', { name: 'Guardar cambios' }))
    expect(await screen.findByText('Escribe el nombre del huésped')).toBeVisible()

    await user.type(name, 'José M.')
    await user.click(screen.getByRole('button', { name: 'Guardar cambios' }))
    expect(await screen.findByText('El teléfono debe tener al menos 7 dígitos')).toBeVisible()
  })

  it('explains when the guest does not exist', async () => {
    mockApi(() => {
      throw apiFailure(404, 'not_found', 'No se encontró el recurso solicitado', { resource: 'guest' })
    })

    renderDetail()

    expect(await screen.findByText('No encontramos a este huésped')).toBeVisible()
    await waitFor(() => {
      expect(screen.getByRole('link', { name: 'Volver a huéspedes' })).toBeVisible()
    })
  })
})
