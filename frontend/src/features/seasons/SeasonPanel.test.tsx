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
import { Component as SeasonsPage } from './SeasonsPage'
import { SEASON_CREATED_MESSAGE, SEASON_UPDATED_MESSAGE } from './SeasonPanel'
import {
  ANTIGUO,
  DOBLE,
  renderWithProviders,
  SUITE,
  seasonsApi,
  seasonSummary,
} from './seasons-test-helpers'

const EASTER = seasonSummary({
  id: 1,
  name: 'Semana Santa',
  rates: [
    { room_type_id: 1, price_per_night: '1200.00' },
    { room_type_id: 3, price_per_night: '700.00' }, // a type closed later
  ],
})
const TAKEN_MESSAGE = 'Ya existe una temporada con ese nombre'

function handlerWith(onWrite: RequestHandler): RequestHandler {
  return (path, init) => {
    if (init?.method === 'POST' || init?.method === 'PATCH') return onWrite(path, init)
    return seasonsApi([EASTER], [DOBLE, SUITE, ANTIGUO])(path)
  }
}

async function openCreatePanel() {
  renderWithProviders(<SeasonsPage />)
  await screen.findByRole('row', { name: /Semana Santa/ })
  await userEvent.click(screen.getAllByRole('button', { name: 'Nueva temporada' })[0]!)
  return within(await screen.findByRole('dialog', { name: 'Nueva temporada' }))
}

async function openEditPanel() {
  renderWithProviders(<SeasonsPage />)
  await screen.findByRole('row', { name: /Semana Santa/ })
  await userEvent.click(screen.getByRole('button', { name: 'Editar Semana Santa' }))
  return within(await screen.findByRole('dialog', { name: 'Editar temporada' }))
}

type Panel = Awaited<ReturnType<typeof openCreatePanel>>

async function fillValid(panel: Panel) {
  const user = userEvent.setup()
  await user.type(panel.getByLabelText(/^Nombre/), '  Verano ')
  await user.type(panel.getByLabelText(/^Fecha inicial/), '2026-07-01')
  await user.type(panel.getByLabelText(/^Fecha final/), '2026-08-31')
  await user.clear(panel.getByLabelText(/^Prioridad/))
  await user.type(panel.getByLabelText(/^Prioridad/), '2')
  await user.type(panel.getByLabelText('Precio de Suite en la temporada'), '1800.50')
  return user
}

describe('SeasonPanel: create', () => {
  beforeEach(() => {
    signInAsManager()
  })
  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  it('opens with a priority of 0 and a price table of the active types with their base price', async () => {
    mockApi(handlerWith(() => seasonSummary()))

    const panel = await openCreatePanel()

    expect(panel.getByLabelText(/^Prioridad/)).toHaveValue('0')
    const rates = within(panel.getByRole('region', { name: 'Precio por tipo de habitación en la temporada' }))
    expect(rates.getAllByRole('columnheader').map((header) => header.textContent)).toEqual([
      'Tipo',
      'Precio base',
      'En la temporada',
    ])
    const rows = rates.getAllByRole('row').slice(1)
    expect(rows).toHaveLength(2) // Doble and Suite; the closed type is not offered
    expect(within(rows[0]!).getByText('Doble')).toBeInTheDocument()
    expect(within(rows[0]!).getByText('$850.00')).toBeInTheDocument()
    expect(within(rows[1]!).getByText('Suite · Departamento')).toBeInTheDocument()
    expect(within(rows[1]!).getByText('$1,500.00')).toBeInTheDocument()
    expect(panel.queryByLabelText('Precio de Antiguo en la temporada')).not.toBeInTheDocument()
    expect(panel.getByText(/precio base en esta temporada/)).toBeInTheDocument()
  })

  it('asks for the name and the dates on submit', async () => {
    const api = mockApi(handlerWith(() => seasonSummary()))
    const panel = await openCreatePanel()

    await userEvent.click(panel.getByRole('button', { name: 'Crear temporada' }))

    expect(await panel.findByText('Escribe el nombre de la temporada')).toBeInTheDocument()
    expect(panel.getByText('Elige la fecha inicial')).toBeInTheDocument()
    expect(panel.getByText('Elige la fecha final')).toBeInTheDocument()
    expect(api).not.toHaveBeenCalledWith('/temporadas', expect.objectContaining({ method: 'POST' }))
  })

  it('validates live: an end date before the start and bad prices are errors while typing', async () => {
    mockApi(handlerWith(() => seasonSummary()))
    const panel = await openCreatePanel()
    const user = userEvent.setup()

    await user.type(panel.getByLabelText(/^Fecha inicial/), '2026-08-01')
    await user.type(panel.getByLabelText(/^Fecha final/), '2026-07-01')
    expect(
      await panel.findByText('La fecha final no puede ser anterior a la inicial'),
    ).toBeInTheDocument()

    await user.type(panel.getByLabelText('Precio de Doble en la temporada'), '-5')
    expect(await panel.findByText('El precio no puede ser negativo')).toBeInTheDocument()
    await user.clear(panel.getByLabelText('Precio de Doble en la temporada'))
    await user.type(panel.getByLabelText('Precio de Doble en la temporada'), '10.123')
    expect(await panel.findByText('Usa máximo 2 decimales')).toBeInTheDocument()
  })

  it('creates the season sending only the typed prices, as decimal strings, and refreshes the list', async () => {
    const api = mockApi(handlerWith(() => seasonSummary({ id: 9, name: 'Verano' })))
    const listCalls = () =>
      api.mock.calls.filter(([path]) => path === '/temporadas?include_inactive=true').length
    const panel = await openCreatePanel()
    const user = await fillValid(panel)
    const listCallsBefore = listCalls()

    await user.click(panel.getByRole('button', { name: 'Crear temporada' }))

    expect(await screen.findByText(SEASON_CREATED_MESSAGE)).toBeInTheDocument()
    expect(api).toHaveBeenCalledWith('/temporadas', {
      method: 'POST',
      body: {
        name: 'Verano',
        start_date: '2026-07-01',
        end_date: '2026-08-31',
        priority: 2,
        rates: [{ room_type_id: 2, price_per_night: '1800.50' }],
      },
    })
    await waitFor(() => {
      expect(listCalls()).toBeGreaterThan(listCallsBefore)
    })
    await waitFor(() => {
      expect(screen.queryByRole('dialog', { name: 'Nueva temporada' })).not.toBeInTheDocument()
    })
  })

  it('saves an overlapping season and warns without blocking, naming the season it crosses', async () => {
    mockApi(
      handlerWith(() =>
        seasonSummary({
          id: 9,
          name: 'Verano',
          overlapping_seasons: [
            {
              id: 1,
              name: 'Semana Santa',
              start_date: '2026-03-29',
              end_date: '2026-04-05',
              priority: 5,
            },
          ],
        }),
      ),
    )
    const panel = await openCreatePanel()
    const user = await fillValid(panel)

    await user.click(panel.getByRole('button', { name: 'Crear temporada' }))

    expect(await screen.findByText(SEASON_CREATED_MESSAGE)).toBeInTheDocument()
    expect(screen.getByText('Se traslapa con «Semana Santa».')).toBeInTheDocument()
    await waitFor(() => {
      expect(screen.queryByRole('dialog', { name: 'Nueva temporada' })).not.toBeInTheDocument()
    })
  })

  it('shows the 409 about a repeated name next to the name field and keeps the panel open', async () => {
    mockApi(
      handlerWith(() => {
        throw apiFailure(409, 'season_name_unavailable', TAKEN_MESSAGE, { name: [TAKEN_MESSAGE] })
      }),
    )
    const panel = await openCreatePanel()
    const user = await fillValid(panel)

    await user.click(panel.getByRole('button', { name: 'Crear temporada' }))

    const nameField = panel.getByLabelText(/^Nombre/)
    await waitFor(() => {
      expect(nameField).toHaveAccessibleDescription(TAKEN_MESSAGE)
    })
    expect(nameField).toBeInvalid()
    expect(screen.getByRole('dialog', { name: 'Nueva temporada' })).toBeInTheDocument()
  })

  it('shows a 422 about the price of a type next to that price', async () => {
    mockApi(
      handlerWith(() => {
        throw apiFailure(422, 'validation_error', 'Los datos enviados no son válidos', {
          'rates.2': ['El monto es demasiado grande'],
        })
      }),
    )
    const panel = await openCreatePanel()
    const user = await fillValid(panel)

    await user.click(panel.getByRole('button', { name: 'Crear temporada' }))

    expect(await panel.findByText('El monto es demasiado grande')).toBeInTheDocument()
    expect(panel.getByLabelText('Precio de Suite en la temporada')).toBeInvalid()
  })

  it('tells when the season could not be created for another reason', async () => {
    mockApi(
      handlerWith(() => {
        throw apiFailure(500, 'internal_error', 'Ocurrió un error inesperado')
      }),
    )
    const panel = await openCreatePanel()
    const user = await fillValid(panel)

    await user.click(panel.getByRole('button', { name: 'Crear temporada' }))

    expect(await screen.findByText('No se pudo crear la temporada')).toBeInTheDocument()
  })
})

describe('SeasonPanel: edit (the same form)', () => {
  beforeEach(() => {
    signInAsManager()
  })
  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  it('opens with the saved values and says the changes apply to new reservations', async () => {
    mockApi(handlerWith(() => EASTER))

    const panel = await openEditPanel()

    expect(panel.getByLabelText(/^Nombre/)).toHaveValue('Semana Santa')
    expect(panel.getByLabelText(/^Fecha inicial/)).toHaveValue('2026-03-29')
    expect(panel.getByLabelText(/^Fecha final/)).toHaveValue('2026-04-05')
    expect(panel.getByLabelText(/^Prioridad/)).toHaveValue('5')
    expect(panel.getByLabelText('Precio de Doble en la temporada')).toHaveValue('1200.00')
    expect(panel.getByLabelText('Precio de Suite en la temporada')).toHaveValue('')
    expect(panel.getByText('Los cambios aplican solo a reservaciones nuevas.')).toBeInTheDocument()
  })

  it('saves the changes with a PATCH and keeps the price of a type that was closed', async () => {
    const api = mockApi(handlerWith(() => EASTER))
    const panel = await openEditPanel()
    const user = userEvent.setup()
    await user.clear(panel.getByLabelText('Precio de Doble en la temporada'))
    await user.type(panel.getByLabelText('Precio de Doble en la temporada'), '1300')
    await user.type(panel.getByLabelText('Precio de Suite en la temporada'), '2000')

    await user.click(panel.getByRole('button', { name: 'Guardar cambios' }))

    expect(await screen.findByText(SEASON_UPDATED_MESSAGE)).toBeInTheDocument()
    expect(api).toHaveBeenCalledWith('/temporadas/1', {
      method: 'PATCH',
      body: {
        name: 'Semana Santa',
        start_date: '2026-03-29',
        end_date: '2026-04-05',
        priority: 5,
        rates: [
          { room_type_id: 1, price_per_night: '1300' },
          { room_type_id: 2, price_per_night: '2000' },
          { room_type_id: 3, price_per_night: '700.00' },
        ],
      },
    })
  })

  it('removes a price by leaving it blank', async () => {
    const api = mockApi(handlerWith(() => EASTER))
    const panel = await openEditPanel()
    await userEvent.clear(panel.getByLabelText('Precio de Doble en la temporada'))

    await userEvent.click(panel.getByRole('button', { name: 'Guardar cambios' }))

    await waitFor(() => {
      expect(api).toHaveBeenCalledWith(
        '/temporadas/1',
        expect.objectContaining({
          body: expect.objectContaining({
            rates: [{ room_type_id: 3, price_per_night: '700.00' }],
          }),
        }),
      )
    })
  })

  it('shows the 409 about a repeated name next to the name field', async () => {
    mockApi(
      handlerWith(() => {
        throw apiFailure(409, 'season_name_unavailable', TAKEN_MESSAGE, { name: [TAKEN_MESSAGE] })
      }),
    )
    const panel = await openEditPanel()
    const user = userEvent.setup()
    await user.clear(panel.getByLabelText(/^Nombre/))
    await user.type(panel.getByLabelText(/^Nombre/), 'Verano')

    await user.click(panel.getByRole('button', { name: 'Guardar cambios' }))

    await waitFor(() => {
      expect(panel.getByLabelText(/^Nombre/)).toHaveAccessibleDescription(TAKEN_MESSAGE)
    })
  })

  it('opens with the defaults for «Nueva temporada» after editing one', async () => {
    mockApi(handlerWith(() => EASTER))
    const panel = await openEditPanel()
    await userEvent.click(panel.getByRole('button', { name: 'Cancelar' }))
    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    })

    await userEvent.click(screen.getAllByRole('button', { name: 'Nueva temporada' })[0]!)

    const created = within(await screen.findByRole('dialog', { name: 'Nueva temporada' }))
    expect(created.getByLabelText(/^Nombre/)).toHaveValue('')
    expect(created.getByLabelText(/^Fecha inicial/)).toHaveValue('')
  })
})
