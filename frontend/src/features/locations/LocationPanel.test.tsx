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
import { LOCATION_CREATED_MESSAGE, LOCATION_UPDATED_MESSAGE } from './LocationPanel'
import { Component as LocationsPage } from './LocationsPage'
import { locationSummary, renderWithProviders } from './locations-test-helpers'

const CENTRO = locationSummary({ id: 1, name: 'Centro', address: 'Calle Hidalgo 12' })
const TAKEN_MESSAGE = 'Ya existe una locación con ese nombre'

function handlerWith(onWrite: RequestHandler): RequestHandler {
  return (path, init) => {
    if (init?.method === 'POST' || init?.method === 'PATCH') return onWrite(path, init)
    return [CENTRO]
  }
}

async function openCreatePanel() {
  renderWithProviders(<LocationsPage />)
  await screen.findByText('Centro')
  await userEvent.click(screen.getByRole('button', { name: 'Nueva locación' }))
  return within(await screen.findByRole('dialog', { name: 'Nueva locación' }))
}

async function openEditPanel() {
  renderWithProviders(<LocationsPage />)
  await screen.findByText('Centro')
  await userEvent.click(screen.getByRole('button', { name: 'Editar Centro' }))
  return within(await screen.findByRole('dialog', { name: 'Editar locación' }))
}

describe('LocationPanel: create', () => {
  beforeEach(() => {
    signInAsManager()
  })
  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  it('asks for the name and the address, both required, in Spanish', async () => {
    const api = mockApi(handlerWith(() => locationSummary()))
    const panel = await openCreatePanel()

    await userEvent.click(panel.getByRole('button', { name: 'Crear locación' }))

    expect(await panel.findByText('Escribe el nombre de la locación')).toBeInTheDocument()
    expect(panel.getByText('Escribe la dirección de la locación')).toBeInTheDocument()
    expect(panel.getByLabelText(/^Nombre/)).toBeInvalid()
    expect(api).not.toHaveBeenCalledWith('/locaciones', expect.objectContaining({ method: 'POST' }))
  })

  it('creates the location trimmed, announces it, closes the panel and refreshes the list', async () => {
    const api = mockApi(handlerWith(() => locationSummary({ id: 9, name: 'Torre Norte' })))
    const listCalls = () =>
      api.mock.calls.filter(([path]) => path === '/locaciones?include_inactive=true').length
    const panel = await openCreatePanel()
    const user = userEvent.setup()
    await user.type(panel.getByLabelText(/^Nombre/), '  Torre Norte ')
    await user.type(panel.getByLabelText(/^Dirección/), ' Av. Reforma 100 ')
    const listCallsBefore = listCalls()

    await user.click(panel.getByRole('button', { name: 'Crear locación' }))

    expect(await screen.findByText(LOCATION_CREATED_MESSAGE)).toBeInTheDocument()
    expect(api).toHaveBeenCalledWith('/locaciones', {
      method: 'POST',
      body: { name: 'Torre Norte', address: 'Av. Reforma 100' },
    })
    await waitFor(() => {
      expect(listCalls()).toBeGreaterThan(listCallsBefore)
    })
    await waitFor(() => {
      expect(screen.queryByRole('dialog', { name: 'Nueva locación' })).not.toBeInTheDocument()
    })
  })

  it('shows the 409 about a repeated name next to the name field and keeps the panel open', async () => {
    mockApi(
      handlerWith(() => {
        throw apiFailure(409, 'location_name_unavailable', TAKEN_MESSAGE, {
          name: [TAKEN_MESSAGE],
        })
      }),
    )
    const panel = await openCreatePanel()
    const user = userEvent.setup()
    await user.type(panel.getByLabelText(/^Nombre/), 'centro')
    await user.type(panel.getByLabelText(/^Dirección/), 'Otra calle')

    await user.click(panel.getByRole('button', { name: 'Crear locación' }))

    const nameField = panel.getByLabelText(/^Nombre/)
    await waitFor(() => {
      expect(nameField).toHaveAccessibleDescription(TAKEN_MESSAGE)
    })
    expect(nameField).toBeInvalid()
    expect(screen.getByRole('dialog', { name: 'Nueva locación' })).toBeInTheDocument()
    expect(screen.queryByText(LOCATION_CREATED_MESSAGE)).not.toBeInTheDocument()
  })

  it('shows a 422 of the API next to its field', async () => {
    mockApi(
      handlerWith(() => {
        throw apiFailure(422, 'validation_error', 'Los datos enviados no son válidos', {
          address: ['Escribe la dirección de la locación'],
        })
      }),
    )
    const panel = await openCreatePanel()
    const user = userEvent.setup()
    await user.type(panel.getByLabelText(/^Nombre/), 'Playa')
    await user.type(panel.getByLabelText(/^Dirección/), 'Calle')

    await user.click(panel.getByRole('button', { name: 'Crear locación' }))

    await waitFor(() => {
      expect(panel.getByLabelText(/^Dirección/)).toHaveAccessibleDescription(
        'Escribe la dirección de la locación',
      )
    })
  })

  it('tells when the location could not be created for another reason', async () => {
    mockApi(
      handlerWith(() => {
        throw apiFailure(500, 'internal_error', 'Ocurrió un error inesperado')
      }),
    )
    const panel = await openCreatePanel()
    const user = userEvent.setup()
    await user.type(panel.getByLabelText(/^Nombre/), 'Playa')
    await user.type(panel.getByLabelText(/^Dirección/), 'Calle')

    await user.click(panel.getByRole('button', { name: 'Crear locación' }))

    expect(await screen.findByText('No se pudo crear la locación')).toBeInTheDocument()
  })
})

describe('LocationPanel: edit (the same form)', () => {
  beforeEach(() => {
    signInAsManager()
  })
  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  it('opens with the saved values and saves the changes with a PATCH', async () => {
    const api = mockApi(handlerWith(() => locationSummary({ address: 'Nueva dirección 3' })))
    const panel = await openEditPanel()
    expect(panel.getByLabelText(/^Nombre/)).toHaveValue('Centro')
    expect(panel.getByLabelText(/^Dirección/)).toHaveValue('Calle Hidalgo 12')
    const user = userEvent.setup()
    await user.clear(panel.getByLabelText(/^Dirección/))
    await user.type(panel.getByLabelText(/^Dirección/), 'Nueva dirección 3')

    await user.click(panel.getByRole('button', { name: 'Guardar cambios' }))

    expect(await screen.findByText(LOCATION_UPDATED_MESSAGE)).toBeInTheDocument()
    expect(api).toHaveBeenCalledWith('/locaciones/1', {
      method: 'PATCH',
      body: { name: 'Centro', address: 'Nueva dirección 3' },
    })
  })

  it('validates with the same rules as the creation', async () => {
    const api = mockApi(handlerWith(() => CENTRO))
    const panel = await openEditPanel()
    await userEvent.clear(panel.getByLabelText(/^Nombre/))

    await userEvent.click(panel.getByRole('button', { name: 'Guardar cambios' }))

    expect(await panel.findByText('Escribe el nombre de la locación')).toBeInTheDocument()
    expect(api).not.toHaveBeenCalledWith('/locaciones/1', expect.anything())
  })

  it('shows the 409 about a repeated name next to the name field', async () => {
    mockApi(
      handlerWith(() => {
        throw apiFailure(409, 'location_name_unavailable', TAKEN_MESSAGE, {
          name: [TAKEN_MESSAGE],
        })
      }),
    )
    const panel = await openEditPanel()
    const user = userEvent.setup()
    await user.clear(panel.getByLabelText(/^Nombre/))
    await user.type(panel.getByLabelText(/^Nombre/), 'Playa')

    await user.click(panel.getByRole('button', { name: 'Guardar cambios' }))

    await waitFor(() => {
      expect(panel.getByLabelText(/^Nombre/)).toHaveAccessibleDescription(TAKEN_MESSAGE)
    })
  })

  it('opens empty for «Nueva locación» after editing one', async () => {
    mockApi(handlerWith(() => CENTRO))
    const panel = await openEditPanel()
    await userEvent.click(panel.getByRole('button', { name: 'Cancelar' }))
    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    })

    await userEvent.click(screen.getByRole('button', { name: 'Nueva locación' }))

    const created = within(await screen.findByRole('dialog', { name: 'Nueva locación' }))
    expect(created.getByLabelText(/^Nombre/)).toHaveValue('')
  })
})
