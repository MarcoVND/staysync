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
import { Component as LocationsPage } from './LocationsPage'
import type { LocationSummary } from './locations-api'
import { locationSummary, renderWithProviders } from './locations-test-helpers'

const CENTRO = locationSummary({ id: 1, name: 'Centro', active_rooms_count: 0 })
const ANTIGUA = locationSummary({ id: 3, name: 'Antigua', is_active: false })

/** A catalog API whose locations change when a PATCH is called, like the real one. */
function statefulApi(initial: LocationSummary[], onPatch?: RequestHandler) {
  let locations = initial
  return mockApi((path, init) => {
    const target = /^\/locaciones\/(\d+)$/.exec(path)
    if (target && init?.method === 'PATCH') {
      if (onPatch) return onPatch(path, init)
      const changes = init.body as Partial<LocationSummary>
      locations = locations.map((location) =>
        location.id === Number(target[1]) ? { ...location, ...changes } : location,
      )
      return locations.find((location) => location.id === Number(target[1]))
    }
    return locations
  })
}

async function openDeactivateDialog(name = 'Centro') {
  renderWithProviders(<LocationsPage />)
  await screen.findByText(name)
  await userEvent.click(screen.getByRole('button', { name: `Desactivar ${name}` }))
  return within(await screen.findByRole('dialog', { name: 'Desactivar locación' }))
}

describe('deactivating and reactivating locations', () => {
  beforeEach(() => {
    signInAsManager()
  })
  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  it('explains why there is no delete before deactivating', async () => {
    statefulApi([CENTRO])

    const dialog = await openDeactivateDialog()

    expect(dialog.getByText(/Las locaciones no se eliminan/)).toBeInTheDocument()
    expect(dialog.getByText(/No hay opción de eliminar/)).toBeInTheDocument()
    expect(dialog.getByText(/conserva sus habitaciones y reservaciones/)).toBeInTheDocument()
  })

  it('does nothing when the manager cancels', async () => {
    const api = statefulApi([CENTRO])
    const dialog = await openDeactivateDialog()

    await userEvent.click(dialog.getByRole('button', { name: 'Cancelar' }))

    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    })
    expect(api).not.toHaveBeenCalledWith('/locaciones/1', expect.anything())
  })

  it('deactivates with a PATCH, announces it and refreshes the list', async () => {
    const api = statefulApi([CENTRO])
    const dialog = await openDeactivateDialog()

    await userEvent.click(dialog.getByRole('button', { name: 'Desactivar' }))

    expect(await screen.findByText('Locación desactivada')).toBeInTheDocument()
    expect(api).toHaveBeenCalledWith('/locaciones/1', {
      method: 'PATCH',
      body: { is_active: false },
    })
    expect(
      await within(await screen.findByRole('row', { name: /Centro/ })).findByText('Inactiva'),
    ).toBeInTheDocument()
    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    })
  })

  it('shows the reason of the 409 inside the dialog and keeps the location active', async () => {
    statefulApi([CENTRO], () => {
      throw apiFailure(409, 'location_has_active_rooms', 'Desactiva primero sus habitaciones', {
        active_rooms: 2,
      })
    })
    const dialog = await openDeactivateDialog()

    await userEvent.click(dialog.getByRole('button', { name: 'Desactivar' }))

    expect(await dialog.findByText('Desactiva primero sus habitaciones')).toBeInTheDocument()
    expect(screen.queryByText('Locación desactivada')).not.toBeInTheDocument()
    expect(within(rowOfCentro()).getByText('Activa')).toBeInTheDocument()
  })

  it('shows the housekeeping staff blocking message of the API as is', async () => {
    const message =
      'No se puede desactivar: tiene 2 personas de limpieza activas asignadas. Reasígnalas o desactívalas primero.'
    statefulApi([CENTRO], () => {
      throw apiFailure(409, 'location_has_housekeeping_users', message, {
        housekeeping_users: 2,
      })
    })
    const dialog = await openDeactivateDialog()

    await userEvent.click(dialog.getByRole('button', { name: 'Desactivar' }))

    expect(await dialog.findByText(message)).toBeInTheDocument()
  })

  it('forgets the refusal when the dialog is closed and opened again', async () => {
    statefulApi([CENTRO], () => {
      throw apiFailure(409, 'location_has_active_rooms', 'Desactiva primero sus habitaciones')
    })
    const dialog = await openDeactivateDialog()
    await userEvent.click(dialog.getByRole('button', { name: 'Desactivar' }))
    await dialog.findByText('Desactiva primero sus habitaciones')
    await userEvent.click(dialog.getByRole('button', { name: 'Cancelar' }))
    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    })

    await userEvent.click(screen.getByRole('button', { name: 'Desactivar Centro' }))

    const again = within(await screen.findByRole('dialog', { name: 'Desactivar locación' }))
    expect(again.queryByText('Desactiva primero sus habitaciones')).not.toBeInTheDocument()
  })

  it('tells when it could not deactivate for another reason', async () => {
    statefulApi([CENTRO], () => {
      throw apiFailure(500, 'internal_error', 'Ocurrió un error inesperado')
    })
    const dialog = await openDeactivateDialog()

    await userEvent.click(dialog.getByRole('button', { name: 'Desactivar' }))

    expect(await screen.findByText('No se pudo desactivar la locación')).toBeInTheDocument()
  })

  it('reactivates without asking, announces it and refreshes the list', async () => {
    const api = statefulApi([ANTIGUA])
    renderWithProviders(<LocationsPage />)
    await screen.findByText('Antigua')

    await userEvent.click(screen.getByRole('button', { name: 'Reactivar Antigua' }))

    expect(await screen.findByText('Locación reactivada')).toBeInTheDocument()
    expect(api).toHaveBeenCalledWith('/locaciones/3', { method: 'PATCH', body: { is_active: true } })
    expect(
      await within(screen.getByRole('row', { name: /Antigua/ })).findByText('Activa'),
    ).toBeInTheDocument()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })
})

function rowOfCentro(): HTMLElement {
  // The dialog is open: the page behind it is aria-hidden.
  return screen.getByRole('row', { name: /Centro/, hidden: true })
}
