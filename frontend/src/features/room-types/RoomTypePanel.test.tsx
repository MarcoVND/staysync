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
import { ROOM_TYPE_CREATED_MESSAGE, ROOM_TYPE_UPDATED_MESSAGE } from './RoomTypePanel'
import { Component as RoomTypesPage } from './RoomTypesPage'
import { renderWithProviders, roomTypeSummary } from './room-types-test-helpers'

const DOBLE = roomTypeSummary({ id: 1, name: 'Doble' })
const TAKEN_MESSAGE = 'Ya existe un tipo de habitación con ese nombre'

function handlerWith(onWrite: RequestHandler): RequestHandler {
  return (path, init) => {
    if (init?.method === 'POST' || init?.method === 'PATCH') return onWrite(path, init)
    return [DOBLE]
  }
}

async function openCreatePanel() {
  renderWithProviders(<RoomTypesPage />)
  await screen.findByText('Doble')
  await userEvent.click(screen.getByRole('button', { name: 'Nuevo tipo' }))
  return within(await screen.findByRole('dialog', { name: 'Nuevo tipo de habitación' }))
}

async function openEditPanel() {
  renderWithProviders(<RoomTypesPage />)
  await screen.findByText('Doble')
  await userEvent.click(screen.getByRole('button', { name: 'Editar Doble' }))
  return within(await screen.findByRole('dialog', { name: 'Editar tipo de habitación' }))
}

type Panel = Awaited<ReturnType<typeof openCreatePanel>>

async function fillValid(panel: Panel) {
  const user = userEvent.setup()
  await user.type(panel.getByLabelText(/^Nombre/), '  Suite ')
  await user.selectOptions(panel.getByLabelText(/^Categoría/), 'Departamento')
  await user.type(panel.getByLabelText(/^Capacidad incluida/), '2')
  await user.type(panel.getByLabelText(/^Capacidad máxima/), '5')
  await user.type(panel.getByLabelText(/^Precio base/), '1200')
  await user.clear(panel.getByLabelText(/^Costo por persona extra/))
  await user.type(panel.getByLabelText(/^Costo por persona extra/), '199.50')
  await user.type(panel.getByLabelText(/^Descripción/), ' Con cocineta ')
  return user
}

describe('RoomTypePanel: create', () => {
  beforeEach(() => {
    signInAsManager()
  })
  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  it('opens with the room category and a free extra person cost, and asks for the rest on submit', async () => {
    const api = mockApi(handlerWith(() => roomTypeSummary()))
    const panel = await openCreatePanel()
    expect(panel.getByLabelText(/^Categoría/)).toHaveValue('room')
    expect(panel.getByLabelText(/^Costo por persona extra/)).toHaveValue('0')

    await userEvent.click(panel.getByRole('button', { name: 'Crear tipo' }))

    expect(await panel.findByText('Escribe el nombre del tipo de habitación')).toBeInTheDocument()
    expect(panel.getByText('Escribe la capacidad incluida')).toBeInTheDocument()
    expect(panel.getByText('Escribe la capacidad máxima')).toBeInTheDocument()
    expect(panel.getByText('Escribe el precio base')).toBeInTheDocument()
    expect(api).not.toHaveBeenCalledWith('/tipos-habitacion', expect.objectContaining({ method: 'POST' }))
  })

  it('validates live: the maximum capacity below the included one is an error while typing', async () => {
    mockApi(handlerWith(() => roomTypeSummary()))
    const panel = await openCreatePanel()
    const user = userEvent.setup()

    await user.type(panel.getByLabelText(/^Capacidad incluida/), '3')
    await user.type(panel.getByLabelText(/^Capacidad máxima/), '2')

    const max = panel.getByLabelText(/^Capacidad máxima/)
    await waitFor(() => {
      expect(max).toHaveAccessibleDescription('La capacidad máxima no puede ser menor que la incluida')
    })
    expect(max).toBeInvalid()

    // Fixing the included capacity (not the maximum) clears it: both fields depend on each other.
    await user.clear(panel.getByLabelText(/^Capacidad incluida/))
    await user.type(panel.getByLabelText(/^Capacidad incluida/), '2')
    await waitFor(() => {
      expect(max).toBeValid()
    })
  })

  it('does not complain about an empty maximum while the included capacity is typed', async () => {
    mockApi(handlerWith(() => roomTypeSummary()))
    const panel = await openCreatePanel()

    await userEvent.type(panel.getByLabelText(/^Capacidad incluida/), '2')

    expect(panel.queryByText('Escribe la capacidad máxima')).not.toBeInTheDocument()
  })

  it('validates live: negative prices and more than two decimals are errors while typing', async () => {
    mockApi(handlerWith(() => roomTypeSummary()))
    const panel = await openCreatePanel()
    const user = userEvent.setup()

    await user.type(panel.getByLabelText(/^Precio base/), '-5')
    expect(await panel.findByText('El precio base no puede ser negativo')).toBeInTheDocument()
    await user.clear(panel.getByLabelText(/^Precio base/))
    await user.type(panel.getByLabelText(/^Precio base/), '10.123')
    expect(await panel.findByText('Usa máximo 2 decimales')).toBeInTheDocument()
    await user.clear(panel.getByLabelText(/^Costo por persona extra/))
    await user.type(panel.getByLabelText(/^Costo por persona extra/), '-1')
    expect(await panel.findByText('El costo por persona extra no puede ser negativo')).toBeInTheDocument()
  })

  it('creates the type with numbers as numbers and prices as decimal strings, and refreshes the list', async () => {
    const api = mockApi(handlerWith(() => roomTypeSummary({ id: 9, name: 'Suite' })))
    const listCalls = () =>
      api.mock.calls.filter(([path]) => path === '/tipos-habitacion?include_inactive=true').length
    const panel = await openCreatePanel()
    const user = await fillValid(panel)
    const listCallsBefore = listCalls()

    await user.click(panel.getByRole('button', { name: 'Crear tipo' }))

    expect(await screen.findByText(ROOM_TYPE_CREATED_MESSAGE)).toBeInTheDocument()
    expect(api).toHaveBeenCalledWith('/tipos-habitacion', {
      method: 'POST',
      body: {
        name: 'Suite',
        category: 'apartment',
        description: 'Con cocineta',
        included_capacity: 2,
        max_capacity: 5,
        base_price: '1200',
        extra_person_price: '199.50',
      },
    })
    await waitFor(() => {
      expect(listCalls()).toBeGreaterThan(listCallsBefore)
    })
    await waitFor(() => {
      expect(screen.queryByRole('dialog', { name: 'Nuevo tipo de habitación' })).not.toBeInTheDocument()
    })
  })

  it('shows the 409 about a repeated name next to the name field and keeps the panel open', async () => {
    mockApi(
      handlerWith(() => {
        throw apiFailure(409, 'room_type_name_unavailable', TAKEN_MESSAGE, { name: [TAKEN_MESSAGE] })
      }),
    )
    const panel = await openCreatePanel()
    const user = await fillValid(panel)

    await user.click(panel.getByRole('button', { name: 'Crear tipo' }))

    const nameField = panel.getByLabelText(/^Nombre/)
    await waitFor(() => {
      expect(nameField).toHaveAccessibleDescription(TAKEN_MESSAGE)
    })
    expect(nameField).toBeInvalid()
    expect(screen.getByRole('dialog', { name: 'Nuevo tipo de habitación' })).toBeInTheDocument()
    expect(screen.queryByText(ROOM_TYPE_CREATED_MESSAGE)).not.toBeInTheDocument()
  })

  it('shows a 422 of the API next to its field (the API rules mirror the form)', async () => {
    mockApi(
      handlerWith(() => {
        throw apiFailure(422, 'validation_error', 'Los datos enviados no son válidos', {
          base_price: ['El monto es demasiado grande'],
        })
      }),
    )
    const panel = await openCreatePanel()
    const user = await fillValid(panel)

    await user.click(panel.getByRole('button', { name: 'Crear tipo' }))

    await waitFor(() => {
      expect(panel.getByLabelText(/^Precio base/)).toHaveAccessibleDescription(
        'El monto es demasiado grande',
      )
    })
  })

  it('tells when the type could not be created for another reason', async () => {
    mockApi(
      handlerWith(() => {
        throw apiFailure(500, 'internal_error', 'Ocurrió un error inesperado')
      }),
    )
    const panel = await openCreatePanel()
    const user = await fillValid(panel)

    await user.click(panel.getByRole('button', { name: 'Crear tipo' }))

    expect(await screen.findByText('No se pudo crear el tipo de habitación')).toBeInTheDocument()
  })
})

describe('RoomTypePanel: edit (the same form)', () => {
  beforeEach(() => {
    signInAsManager()
  })
  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  it('opens with the saved values and saves the changes with a PATCH', async () => {
    const api = mockApi(handlerWith(() => DOBLE))
    const panel = await openEditPanel()
    expect(panel.getByLabelText(/^Nombre/)).toHaveValue('Doble')
    expect(panel.getByLabelText(/^Capacidad incluida/)).toHaveValue('2')
    expect(panel.getByLabelText(/^Capacidad máxima/)).toHaveValue('4')
    expect(panel.getByLabelText(/^Precio base/)).toHaveValue('850.00')
    expect(panel.getByLabelText(/^Descripción/)).toHaveValue('Dos camas matrimoniales')
    const user = userEvent.setup()
    await user.clear(panel.getByLabelText(/^Precio base/))
    await user.type(panel.getByLabelText(/^Precio base/), '900')
    await user.clear(panel.getByLabelText(/^Descripción/))

    await user.click(panel.getByRole('button', { name: 'Guardar cambios' }))

    expect(await screen.findByText(ROOM_TYPE_UPDATED_MESSAGE)).toBeInTheDocument()
    expect(api).toHaveBeenCalledWith('/tipos-habitacion/1', {
      method: 'PATCH',
      body: {
        name: 'Doble',
        category: 'room',
        description: null,
        included_capacity: 2,
        max_capacity: 4,
        base_price: '900',
        extra_person_price: '150.00',
      },
    })
  })

  it('validates with the same rules as the creation', async () => {
    const api = mockApi(handlerWith(() => DOBLE))
    const panel = await openEditPanel()
    const user = userEvent.setup()
    await user.clear(panel.getByLabelText(/^Capacidad incluida/))
    await user.type(panel.getByLabelText(/^Capacidad incluida/), '6') // the maximum is 4

    expect(
      await panel.findByText('La capacidad máxima no puede ser menor que la incluida'),
    ).toBeInTheDocument()
    await user.click(panel.getByRole('button', { name: 'Guardar cambios' }))

    expect(api).not.toHaveBeenCalledWith('/tipos-habitacion/1', expect.anything())
  })

  it('shows the 409 about a repeated name next to the name field', async () => {
    mockApi(
      handlerWith(() => {
        throw apiFailure(409, 'room_type_name_unavailable', TAKEN_MESSAGE, { name: [TAKEN_MESSAGE] })
      }),
    )
    const panel = await openEditPanel()
    const user = userEvent.setup()
    await user.clear(panel.getByLabelText(/^Nombre/))
    await user.type(panel.getByLabelText(/^Nombre/), 'Suite')

    await user.click(panel.getByRole('button', { name: 'Guardar cambios' }))

    await waitFor(() => {
      expect(panel.getByLabelText(/^Nombre/)).toHaveAccessibleDescription(TAKEN_MESSAGE)
    })
  })

  it('opens with the defaults for «Nuevo tipo» after editing one', async () => {
    mockApi(handlerWith(() => DOBLE))
    const panel = await openEditPanel()
    await userEvent.click(panel.getByRole('button', { name: 'Cancelar' }))
    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    })

    await userEvent.click(screen.getByRole('button', { name: 'Nuevo tipo' }))

    const created = within(await screen.findByRole('dialog', { name: 'Nuevo tipo de habitación' }))
    expect(created.getByLabelText(/^Nombre/)).toHaveValue('')
    expect(created.getByLabelText(/^Capacidad máxima/)).toHaveValue('')
  })
})
