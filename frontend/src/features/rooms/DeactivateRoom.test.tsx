import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { hotelSessionStore } from '../../shared/auth'
import {
  apiFailure,
  mockApi,
  signInAsManager,
  type RequestHandler,
} from '../../shared/testing/api-test-helpers'
import { Component as RoomsPage } from './RoomsPage'
import type { RoomSummary } from './rooms-api'
import { renderWithProviders, roomSummary, roomsApi } from './rooms-test-helpers'

const R101 = roomSummary({ id: 1, code: '101' })
const CLOSED = roomSummary({ id: 4, code: '999', is_active: false })

/** A hotel API whose rooms change when a PATCH is called, like the real one. */
function statefulApi(initial: RoomSummary[], onPatch?: RequestHandler) {
  let rooms = initial
  const catalogs = roomsApi({ rooms: [] })
  return mockApi((path, init) => {
    const target = /^\/habitaciones\/(\d+)$/.exec(path)
    if (target && init?.method === 'PATCH') {
      if (onPatch) return onPatch(path, init)
      const changes = init.body as Partial<RoomSummary>
      rooms = rooms.map((room) => (room.id === Number(target[1]) ? { ...room, ...changes } : room))
      return rooms.find((room) => room.id === Number(target[1]))
    }
    if (path.startsWith('/habitaciones')) return rooms
    return catalogs(path, init)
  })
}

async function openDeactivateDialog(code = '101') {
  renderWithProviders(<RoomsPage />)
  await screen.findByText(code)
  await userEvent.click(screen.getByRole('button', { name: `Desactivar ${code} de Centro` }))
  return within(await screen.findByRole('dialog', { name: 'Desactivar habitación' }))
}

describe('deactivating and reactivating rooms', () => {
  beforeEach(() => {
    signInAsManager()
  })
  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  it('explains why there is no delete and what blocks a deactivation', async () => {
    statefulApi([R101])

    const dialog = await openDeactivateDialog()

    expect(dialog.getByText(/No hay opción de eliminar/)).toBeInTheDocument()
    expect(dialog.getByText(/no tiene reservaciones futuras activas/)).toBeInTheDocument()
    expect(dialog.getByText(/aparecer en la disponibilidad/)).toBeInTheDocument()
  })

  it('does nothing when the manager cancels', async () => {
    const api = statefulApi([R101])
    const dialog = await openDeactivateDialog()

    await userEvent.click(dialog.getByRole('button', { name: 'Cancelar' }))

    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    })
    expect(api).not.toHaveBeenCalledWith('/habitaciones/1', expect.anything())
  })

  it('deactivates with a PATCH, announces it and refreshes the list', async () => {
    const api = statefulApi([R101])
    const dialog = await openDeactivateDialog()

    await userEvent.click(dialog.getByRole('button', { name: 'Desactivar' }))

    expect(await screen.findByText('Habitación desactivada')).toBeInTheDocument()
    expect(api).toHaveBeenCalledWith('/habitaciones/1', {
      method: 'PATCH',
      body: { is_active: false },
    })
    expect(
      await within(await screen.findByRole('row', { name: /101/ })).findByText('Inactiva'),
    ).toBeInTheDocument()
    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    })
  })

  it('shows the reason of the 409 with the folios as links to their reservations', async () => {
    statefulApi([R101], () => {
      throw apiFailure(
        409,
        'room_has_active_reservations',
        'No se puede desactivar: tiene reservaciones futuras activas',
        { reservations: [{ id: 12, folio: 'R-0012' }, { id: 15, folio: 'R-0015' }] },
      )
    })
    const dialog = await openDeactivateDialog()

    await userEvent.click(dialog.getByRole('button', { name: 'Desactivar' }))

    expect(
      await dialog.findByText(/No se puede desactivar: tiene reservaciones futuras activas\./),
    ).toBeInTheDocument()
    expect(dialog.getByRole('link', { name: 'R-0012' })).toHaveAttribute('href', '/reservaciones/12')
    expect(dialog.getByRole('link', { name: 'R-0015' })).toHaveAttribute('href', '/reservaciones/15')
    expect(screen.queryByText('Habitación desactivada')).not.toBeInTheDocument()
    expect(
      within(screen.getByRole('row', { name: /101/, hidden: true })).getByText('Activa'),
    ).toBeInTheDocument()
  })

  it('follows a folio link to the reservation', async () => {
    statefulApi([R101], () => {
      throw apiFailure(409, 'room_has_active_reservations', 'No se puede desactivar', {
        reservations: [{ id: 12, folio: 'R-0012' }],
      })
    })
    const dialog = await openDeactivateDialog()
    await userEvent.click(dialog.getByRole('button', { name: 'Desactivar' }))

    await userEvent.click(await dialog.findByRole('link', { name: 'R-0012' }))

    expect(await screen.findByRole('heading', { name: 'Detalle de la reservación' })).toBeInTheDocument()
  })

  it('tells when the room could not be deactivated for another reason', async () => {
    statefulApi([R101], () => {
      throw apiFailure(500, 'internal_error', 'Ocurrió un error inesperado')
    })
    const dialog = await openDeactivateDialog()

    await userEvent.click(dialog.getByRole('button', { name: 'Desactivar' }))

    expect(await screen.findByText('No se pudo desactivar la habitación')).toBeInTheDocument()
  })

  it('reactivates a closed room with one click and refreshes the list', async () => {
    const api = statefulApi([CLOSED])
    renderWithProviders(<RoomsPage />)
    await screen.findByText('999')

    await userEvent.click(screen.getByRole('button', { name: 'Reactivar 999 de Centro' }))

    expect(await screen.findByText('Habitación reactivada')).toBeInTheDocument()
    expect(api).toHaveBeenCalledWith('/habitaciones/4', { method: 'PATCH', body: { is_active: true } })
    expect(
      await within(await screen.findByRole('row', { name: /999/ })).findByText('Activa'),
    ).toBeInTheDocument()
  })

  it('shows the reason when reactivating is refused because its location is closed', async () => {
    statefulApi([CLOSED], () => {
      throw apiFailure(422, 'validation_error', 'Los datos enviados no son válidos', {
        location_id: ['Selecciona una locación activa del hotel'],
      })
    })
    renderWithProviders(<RoomsPage />)
    await screen.findByText('999')

    await userEvent.click(screen.getByRole('button', { name: 'Reactivar 999 de Centro' }))

    expect(await screen.findByText('No se pudo reactivar la habitación')).toBeInTheDocument()
    expect(screen.getByText('Selecciona una locación activa del hotel')).toBeInTheDocument()
  })
})
