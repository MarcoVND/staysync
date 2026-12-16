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
import { Component as RoomTypesPage } from './RoomTypesPage'
import type { RoomTypeSummary } from './room-types-api'
import { renderWithProviders, roomTypeSummary } from './room-types-test-helpers'

const DOBLE = roomTypeSummary({ id: 1, name: 'Doble' })
const ANTIGUO = roomTypeSummary({ id: 3, name: 'Antiguo', is_active: false })

/** A catalog API whose types change when a PATCH is called, like the real one. */
function statefulApi(initial: RoomTypeSummary[], onPatch?: RequestHandler) {
  let types = initial
  return mockApi((path, init) => {
    const target = /^\/tipos-habitacion\/(\d+)$/.exec(path)
    if (target && init?.method === 'PATCH') {
      if (onPatch) return onPatch(path, init)
      const changes = init.body as Partial<RoomTypeSummary>
      types = types.map((type) => (type.id === Number(target[1]) ? { ...type, ...changes } : type))
      return types.find((type) => type.id === Number(target[1]))
    }
    return types
  })
}

async function openDeactivateDialog(name = 'Doble') {
  renderWithProviders(<RoomTypesPage />)
  await screen.findByText(name)
  await userEvent.click(screen.getByRole('button', { name: `Desactivar ${name}` }))
  return within(await screen.findByRole('dialog', { name: 'Desactivar tipo de habitación' }))
}

describe('deactivating and reactivating room types', () => {
  beforeEach(() => {
    signInAsManager()
  })
  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  it('explains why there is no delete and what blocks a deactivation', async () => {
    statefulApi([DOBLE])

    const dialog = await openDeactivateDialog()

    expect(dialog.getByText(/Los tipos no se eliminan/)).toBeInTheDocument()
    expect(dialog.getByText(/No hay opción de eliminar/)).toBeInTheDocument()
    expect(dialog.getByText(/ya no tiene habitaciones activas/)).toBeInTheDocument()
  })

  it('does nothing when the manager cancels', async () => {
    const api = statefulApi([DOBLE])
    const dialog = await openDeactivateDialog()

    await userEvent.click(dialog.getByRole('button', { name: 'Cancelar' }))

    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    })
    expect(api).not.toHaveBeenCalledWith('/tipos-habitacion/1', expect.anything())
  })

  it('deactivates with a PATCH, announces it and refreshes the list', async () => {
    const api = statefulApi([DOBLE])
    const dialog = await openDeactivateDialog()

    await userEvent.click(dialog.getByRole('button', { name: 'Desactivar' }))

    expect(await screen.findByText('Tipo de habitación desactivado')).toBeInTheDocument()
    expect(api).toHaveBeenCalledWith('/tipos-habitacion/1', {
      method: 'PATCH',
      body: { is_active: false },
    })
    expect(
      await within(await screen.findByRole('row', { name: /Doble/ })).findByText('Inactivo'),
    ).toBeInTheDocument()
    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    })
  })

  it('shows the reason of the 409 with the number of active rooms inside the dialog', async () => {
    statefulApi([DOBLE], () => {
      throw apiFailure(409, 'room_type_has_active_rooms', 'Desactiva primero sus habitaciones', {
        active_rooms: 3,
      })
    })
    const dialog = await openDeactivateDialog()

    await userEvent.click(dialog.getByRole('button', { name: 'Desactivar' }))

    expect(
      await dialog.findByText('Desactiva primero sus habitaciones Tiene 3 habitaciones activas.'),
    ).toBeInTheDocument()
    expect(screen.queryByText('Tipo de habitación desactivado')).not.toBeInTheDocument()
    // The dialog is open: the page behind it is aria-hidden.
    expect(
      within(screen.getByRole('row', { name: /Doble/, hidden: true })).getByText('Activo'),
    ).toBeInTheDocument()
  })

  it('writes the singular when only one room blocks it', async () => {
    statefulApi([DOBLE], () => {
      throw apiFailure(409, 'room_type_has_active_rooms', 'Desactiva primero sus habitaciones', {
        active_rooms: 1,
      })
    })
    const dialog = await openDeactivateDialog()

    await userEvent.click(dialog.getByRole('button', { name: 'Desactivar' }))

    expect(await dialog.findByText(/Tiene 1 habitación activa\./)).toBeInTheDocument()
  })

  it('forgets the refusal when the dialog is closed and opened again', async () => {
    statefulApi([DOBLE], () => {
      throw apiFailure(409, 'room_type_has_active_rooms', 'Desactiva primero sus habitaciones')
    })
    const dialog = await openDeactivateDialog()
    await userEvent.click(dialog.getByRole('button', { name: 'Desactivar' }))
    await dialog.findByText(/Desactiva primero sus habitaciones/)
    await userEvent.click(dialog.getByRole('button', { name: 'Cancelar' }))
    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    })

    await userEvent.click(screen.getByRole('button', { name: 'Desactivar Doble' }))

    const again = within(await screen.findByRole('dialog', { name: 'Desactivar tipo de habitación' }))
    expect(again.queryByText(/Desactiva primero sus habitaciones/)).not.toBeInTheDocument()
  })

  it('tells when it could not deactivate for another reason', async () => {
    statefulApi([DOBLE], () => {
      throw apiFailure(500, 'internal_error', 'Ocurrió un error inesperado')
    })
    const dialog = await openDeactivateDialog()

    await userEvent.click(dialog.getByRole('button', { name: 'Desactivar' }))

    expect(await screen.findByText('No se pudo desactivar el tipo de habitación')).toBeInTheDocument()
  })

  it('reactivates without asking, announces it and refreshes the list', async () => {
    const api = statefulApi([ANTIGUO])
    renderWithProviders(<RoomTypesPage />)
    await screen.findByText('Antiguo')

    await userEvent.click(screen.getByRole('button', { name: 'Reactivar Antiguo' }))

    expect(await screen.findByText('Tipo de habitación reactivado')).toBeInTheDocument()
    expect(api).toHaveBeenCalledWith('/tipos-habitacion/3', {
      method: 'PATCH',
      body: { is_active: true },
    })
    expect(
      await within(screen.getByRole('row', { name: /Antiguo/ })).findByText('Activo'),
    ).toBeInTheDocument()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })
})
