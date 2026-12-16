import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { hotelSessionStore } from '../../shared/auth'
import { apiFailure, mockApi, signInAsManager } from '../../shared/testing/api-test-helpers'
import { ROOM_CREATED_MESSAGE, ROOM_UPDATED_MESSAGE } from './RoomPanel'
import { Component as RoomsPage } from './RoomsPage'
import { renderWithProviders, roomSummary, roomsApi, type RoomsApiData } from './rooms-test-helpers'

const R101 = roomSummary({ id: 1, code: '101', notes: 'Vista al jardín', status: 'occupied' })
const TAKEN_MESSAGE = 'Ya existe una habitación con ese número o nombre en la locación'

async function openCreatePanel(data: Partial<RoomsApiData> = {}) {
  const api = mockApi(roomsApi({ rooms: [R101], ...data }))
  renderWithProviders(<RoomsPage />)
  await screen.findByText('101')
  await userEvent.click(screen.getByRole('button', { name: 'Nueva habitación' }))
  const panel = within(await screen.findByRole('dialog', { name: 'Nueva habitación' }))
  // The select options come from the catalogs, which load beside the list.
  await panel.findByRole('option', { name: 'Torre Norte' })
  return { api, panel }
}

async function openEditPanel(data: Partial<RoomsApiData> = {}) {
  const api = mockApi(roomsApi({ rooms: [R101], ...data }))
  renderWithProviders(<RoomsPage />)
  await screen.findByText('101')
  await userEvent.click(screen.getByRole('button', { name: 'Editar 101 de Centro' }))
  const panel = within(await screen.findByRole('dialog', { name: 'Editar habitación' }))
  await panel.findByRole('option', { name: 'Torre Norte' })
  return { api, panel }
}

type Panel = Awaited<ReturnType<typeof openCreatePanel>>['panel']

async function fillValid(panel: Panel) {
  const user = userEvent.setup()
  await user.type(panel.getByLabelText(/^Número o nombre/), '  202 ')
  await user.selectOptions(panel.getByLabelText(/^Locación/), 'Torre Norte')
  await user.selectOptions(panel.getByLabelText(/^Tipo de habitación/), 'Doble')
  await user.type(panel.getByLabelText(/^Notas/), ' Esquina ')
  return user
}

describe('RoomPanel: create', () => {
  beforeEach(() => {
    signInAsManager()
  })
  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  it('asks for the code, the location and the type on submit', async () => {
    const { api, panel } = await openCreatePanel()

    await userEvent.click(panel.getByRole('button', { name: 'Crear habitación' }))

    expect(await panel.findByText('Escribe el número o nombre de la habitación')).toBeInTheDocument()
    expect(panel.getByText('Selecciona la locación')).toBeInTheDocument()
    expect(panel.getByText('Selecciona el tipo de habitación')).toBeInTheDocument()
    expect(api).not.toHaveBeenCalledWith('/habitaciones', expect.objectContaining({ method: 'POST' }))
  })

  it('offers only the active locations and types, with «Departamento» on the apartment types', async () => {
    const { panel } = await openCreatePanel()

    expect(
      panel.getAllByRole('option').map((option) => option.textContent),
    ).toEqual([
      'Selecciona una locación',
      'Centro',
      'Torre Norte',
      'Selecciona un tipo',
      'Doble',
      'Loft · Departamento',
    ])
  })

  it('does not offer a status: a new room is born «Disponible» and the form has no such field', async () => {
    const { panel } = await openCreatePanel()

    expect(panel.queryByLabelText(/Estado/)).not.toBeInTheDocument()
    expect(panel.getByText(/Nace disponible y activa/)).toBeInTheDocument()
  })

  it('validates live: a code of more than 30 characters is an error while typing', async () => {
    const { panel } = await openCreatePanel()

    await userEvent.type(panel.getByLabelText(/^Número o nombre/), 'x'.repeat(31))

    expect(
      await panel.findByText('El número o nombre no puede tener más de 30 caracteres'),
    ).toBeInTheDocument()
  })

  it('creates the room with ids as numbers, announces it and refreshes the list', async () => {
    const { api, panel } = await openCreatePanel({ onWrite: () => roomSummary({ id: 9 }) })
    const user = await fillValid(panel)
    const listCalls = () =>
      api.mock.calls.filter(([path]) => path === '/habitaciones?include_inactive=true').length
    const before = listCalls()

    await user.click(panel.getByRole('button', { name: 'Crear habitación' }))

    expect(await screen.findByText(ROOM_CREATED_MESSAGE)).toBeInTheDocument()
    expect(api).toHaveBeenCalledWith('/habitaciones', {
      method: 'POST',
      body: { code: '202', location_id: 2, room_type_id: 1, notes: 'Esquina' },
    })
    await waitFor(() => {
      expect(listCalls()).toBeGreaterThan(before)
    })
    await waitFor(() => {
      expect(screen.queryByRole('dialog', { name: 'Nueva habitación' })).not.toBeInTheDocument()
    })
  })

  it('shows the 409 of a repeated code next to the code field and keeps the panel open', async () => {
    const { panel } = await openCreatePanel({
      onWrite: () => {
        throw apiFailure(409, 'room_code_unavailable', TAKEN_MESSAGE, { code: [TAKEN_MESSAGE] })
      },
    })
    const user = await fillValid(panel)

    await user.click(panel.getByRole('button', { name: 'Crear habitación' }))

    const code = panel.getByLabelText(/^Número o nombre/)
    await waitFor(() => {
      expect(code).toHaveAccessibleDescription(expect.stringContaining(TAKEN_MESSAGE))
    })
    expect(code).toBeInvalid()
    expect(screen.getByRole('dialog', { name: 'Nueva habitación' })).toBeInTheDocument()
    expect(screen.queryByText(ROOM_CREATED_MESSAGE)).not.toBeInTheDocument()
  })

  it('shows a 422 about the location next to the location field', async () => {
    const { panel } = await openCreatePanel({
      onWrite: () => {
        throw apiFailure(422, 'validation_error', 'Los datos enviados no son válidos', {
          location_id: ['Selecciona una locación activa del hotel'],
        })
      },
    })
    const user = await fillValid(panel)

    await user.click(panel.getByRole('button', { name: 'Crear habitación' }))

    await waitFor(() => {
      expect(panel.getByLabelText(/^Locación/)).toHaveAccessibleDescription(
        'Selecciona una locación activa del hotel',
      )
    })
  })

  it('tells when the room could not be created for another reason', async () => {
    const { panel } = await openCreatePanel({
      onWrite: () => {
        throw apiFailure(500, 'internal_error', 'Ocurrió un error inesperado')
      },
    })
    const user = await fillValid(panel)

    await user.click(panel.getByRole('button', { name: 'Crear habitación' }))

    expect(await screen.findByText('No se pudo crear la habitación')).toBeInTheDocument()
  })
})

describe('RoomPanel: edit (the same form)', () => {
  beforeEach(() => {
    signInAsManager()
  })
  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  it('opens with the saved values and shows the status read-only', async () => {
    const { panel } = await openEditPanel()

    expect(panel.getByLabelText(/^Número o nombre/)).toHaveValue('101')
    expect(panel.getByLabelText(/^Locación/)).toHaveDisplayValue('Centro')
    expect(panel.getByLabelText(/^Tipo de habitación/)).toHaveDisplayValue('Doble')
    expect(panel.getByLabelText(/^Notas/)).toHaveValue('Vista al jardín')
    expect(panel.getByText('Estado actual')).toBeInTheDocument()
    expect(panel.getByText('Ocupada')).toBeInTheDocument()
    expect(panel.getByText(/no se edita aquí/)).toBeInTheDocument()
    expect(panel.queryByRole('combobox', { name: /Estado/ })).not.toBeInTheDocument()
  })

  it('saves the changes with a PATCH that carries no status', async () => {
    const { api, panel } = await openEditPanel({ onWrite: () => R101 })
    const user = userEvent.setup()
    await user.clear(panel.getByLabelText(/^Número o nombre/))
    await user.type(panel.getByLabelText(/^Número o nombre/), '102')
    await user.selectOptions(panel.getByLabelText(/^Tipo de habitación/), 'Loft · Departamento')

    await user.click(panel.getByRole('button', { name: 'Guardar cambios' }))

    expect(await screen.findByText(ROOM_UPDATED_MESSAGE)).toBeInTheDocument()
    expect(api).toHaveBeenCalledWith('/habitaciones/1', {
      method: 'PATCH',
      body: { code: '102', location_id: 1, room_type_id: 2, notes: 'Vista al jardín' },
    })
  })

  it('keeps the closed location of a room in its select, marked as inactive', async () => {
    mockApi(
      roomsApi({
        rooms: [roomSummary({ id: 4, code: '999', is_active: false, location: { id: 3, name: 'Cerrada' } })],
      }),
    )
    renderWithProviders(<RoomsPage />)
    await screen.findByText('999')
    await userEvent.click(screen.getByRole('button', { name: 'Editar 999 de Cerrada' }))
    const panel = within(await screen.findByRole('dialog', { name: 'Editar habitación' }))

    await waitFor(() => {
      expect(panel.getByLabelText(/^Locación/)).toHaveDisplayValue('Cerrada (inactiva)')
    })
  })

  it('lists the folios as links to their reservation when moving the room is refused (409)', async () => {
    const { panel } = await openEditPanel({
      onWrite: () => {
        throw apiFailure(
          409,
          'room_has_active_reservations',
          'No se puede cambiar la locación ni el tipo: tiene reservaciones futuras activas',
          { reservations: [{ id: 12, folio: 'R-0012' }, { id: 15, folio: 'R-0015' }] },
        )
      },
    })
    const user = userEvent.setup()
    await user.selectOptions(panel.getByLabelText(/^Locación/), 'Torre Norte')

    await user.click(panel.getByRole('button', { name: 'Guardar cambios' }))

    expect(
      await panel.findByText(/No se puede cambiar la locación ni el tipo/),
    ).toBeInTheDocument()
    expect(panel.getByRole('link', { name: 'R-0012' })).toHaveAttribute('href', '/reservaciones/12')
    expect(panel.getByRole('link', { name: 'R-0015' })).toHaveAttribute('href', '/reservaciones/15')
    expect(screen.queryByText(ROOM_UPDATED_MESSAGE)).not.toBeInTheDocument()
    expect(screen.queryByText('No se pudieron guardar los cambios')).not.toBeInTheDocument()
  })
})
