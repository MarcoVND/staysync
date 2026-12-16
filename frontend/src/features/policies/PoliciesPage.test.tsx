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
import { Component as PoliciesPage, POLICIES_SAVED_MESSAGE } from './PoliciesPage'
import { policiesSummary, renderWithProviders } from './policies-test-helpers'

const ME = {
  id: 1,
  full_name: 'Ana López',
  email: 'ana@hotel.mx',
  role: 'manager',
  location_id: null,
  location: null,
  hotel_name: 'Hotel Real del Gorrión',
  hotel_timezone: 'America/Cancun',
  home_module: 'dashboard',
  modules: [],
}

function handlerWith(onPut: RequestHandler, policies = policiesSummary()): RequestHandler {
  return (path, init) => {
    if (init?.method === 'PUT') return onPut(path, init)
    if (path === '/auth/me') return ME
    return policies
  }
}

async function openPage() {
  renderWithProviders(<PoliciesPage />)
  await screen.findByLabelText(/^Anticipo/)
}

async function setZone(user: ReturnType<typeof userEvent.setup>, zone: string) {
  await user.selectOptions(screen.getByLabelText(/^Zona horaria/), zone)
}

describe('PoliciesPage', () => {
  beforeEach(() => {
    signInAsManager()
  })
  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  it('shows the saved policies in the form, with the defaults of a new hotel', async () => {
    const api = mockApi(handlerWith(() => policiesSummary()))

    await openPage()

    expect(api).toHaveBeenCalledWith('/politicas')
    expect(screen.getByRole('heading', { level: 1, name: 'Políticas' })).toBeInTheDocument()
    expect(screen.getByLabelText(/^Anticipo/)).toHaveValue('50')
    expect(screen.getByLabelText(/^Tiempo de apartado/)).toHaveValue('24')
    expect(screen.getByLabelText(/^Vigencia del anticipo/)).toHaveValue('3')
    expect(screen.getByLabelText(/^Unidad de la vigencia/)).toHaveValue('month')
    expect(screen.getByLabelText(/^Hora de check-in/)).toHaveValue('15:00')
    expect(screen.getByLabelText(/^Hora de check-out/)).toHaveValue('12:00')
    expect(screen.getByLabelText(/^Zona horaria/)).toHaveValue('America/Mexico_City')
  })

  it('says the policies apply to the new reservations and who changed them last, in the hotel time zone', async () => {
    mockApi(
      handlerWith(
        () => policiesSummary(),
        policiesSummary({
          updated_by: { id: 1, full_name: 'Ana López' },
          updated_at: '2026-12-14T16:30:00Z', // 10:30 in Mexico City
        }),
      ),
    )

    await openPage()

    expect(screen.getByText(/Aplica a las reservaciones nuevas/)).toBeInTheDocument()
    expect(screen.getByText('Último cambio: Ana López, 14 dic 2026, 10:30')).toBeInTheDocument()
  })

  it('says so when nobody has changed the initial values', async () => {
    mockApi(handlerWith(() => policiesSummary()))

    await openPage()

    expect(screen.getByText('Aún no se han cambiado los valores iniciales.')).toBeInTheDocument()
    expect(screen.queryByText(/Último cambio/)).not.toBeInTheDocument()
  })

  it('links back to the Configuración hub', async () => {
    mockApi(handlerWith(() => policiesSummary()))
    await openPage()

    const breadcrumb = screen.getByRole('navigation', { name: 'Ruta de navegación' })
    expect(within(breadcrumb).getByRole('link', { name: 'Configuración' })).toHaveAttribute(
      'href',
      '/configuracion',
    )
    expect(within(breadcrumb).getByText('Políticas')).toHaveAttribute('aria-current', 'page')
  })

  it('shows an error with «Reintentar» that loads again', async () => {
    let fail = true
    mockApi(() => {
      if (fail) throw apiFailure(500, 'internal_error', 'Ocurrió un error inesperado')
      return policiesSummary()
    })
    renderWithProviders(<PoliciesPage />)

    const retry = await screen.findByRole('button', { name: 'Reintentar' })
    fail = false
    await userEvent.click(retry)

    expect(await screen.findByLabelText(/^Anticipo/)).toBeInTheDocument()
  })

  it('validates while typing, with the same rules as the API', async () => {
    mockApi(handlerWith(() => policiesSummary()))
    await openPage()
    const user = userEvent.setup()

    await user.clear(screen.getByLabelText(/^Anticipo/))
    await user.type(screen.getByLabelText(/^Anticipo/), '101')
    expect(await screen.findByText('El anticipo debe estar entre 0 y 100 por ciento')).toBeInTheDocument()
    await user.clear(screen.getByLabelText(/^Tiempo de apartado/))
    await user.type(screen.getByLabelText(/^Tiempo de apartado/), '0')
    expect(await screen.findByText('El tiempo de apartado debe ser de 1 a 8760 horas')).toBeInTheDocument()
    await user.clear(screen.getByLabelText(/^Vigencia del anticipo/))
    await user.type(screen.getByLabelText(/^Vigencia del anticipo/), '0')
    expect(await screen.findByText('La vigencia debe ser de 1 a 999')).toBeInTheDocument()
  })

  it('does not send anything while a value is invalid', async () => {
    const api = mockApi(handlerWith(() => policiesSummary()))
    await openPage()
    const user = userEvent.setup()
    await user.clear(screen.getByLabelText(/^Anticipo/))
    await user.type(screen.getByLabelText(/^Anticipo/), '-4')

    await user.click(screen.getByRole('button', { name: 'Guardar políticas' }))

    expect(api).not.toHaveBeenCalledWith('/politicas', expect.objectContaining({ method: 'PUT' }))
  })

  it('saves every policy with a PUT, notifies and refreshes the time zone of the session', async () => {
    const api = mockApi(
      handlerWith(() =>
        policiesSummary({
          deposit_percentage: '30.00',
          timezone: 'America/Cancun',
          updated_by: { id: 1, full_name: 'Ana López' },
          updated_at: '2026-12-15T18:00:00Z',
        }),
      ),
    )
    await openPage()
    const user = userEvent.setup()
    await user.clear(screen.getByLabelText(/^Anticipo/))
    await user.type(screen.getByLabelText(/^Anticipo/), '30')
    await user.clear(screen.getByLabelText(/^Tiempo de apartado/))
    await user.type(screen.getByLabelText(/^Tiempo de apartado/), '48')
    await user.selectOptions(screen.getByLabelText(/^Unidad de la vigencia/), 'Días')
    await user.clear(screen.getByLabelText(/^Vigencia del anticipo/))
    await user.type(screen.getByLabelText(/^Vigencia del anticipo/), '90')
    await setZone(user, 'America/Cancun')

    await user.click(screen.getByRole('button', { name: 'Guardar políticas' }))

    expect(await screen.findByText(POLICIES_SAVED_MESSAGE)).toBeInTheDocument()
    expect(api).toHaveBeenCalledWith('/politicas', {
      method: 'PUT',
      body: {
        deposit_percentage: '30',
        hold_hours: 48,
        reschedule_validity_value: 90,
        reschedule_validity_unit: 'day',
        check_in_time: '15:00',
        check_out_time: '12:00',
        timezone: 'America/Cancun',
      },
    })
    await waitFor(() => {
      expect(hotelSessionStore.getSession()?.user.hotel_timezone).toBe('America/Cancun')
    })
    expect(api).toHaveBeenCalledWith('/auth/me')
    expect(await screen.findByText(/Último cambio: Ana López/)).toBeInTheDocument()
  })

  it('shows a 422 of the API next to its field', async () => {
    mockApi(
      handlerWith(() => {
        throw apiFailure(422, 'validation_error', 'Los datos enviados no son válidos', {
          timezone: ['Selecciona una zona horaria válida, por ejemplo America/Mexico_City'],
        })
      }),
    )
    await openPage()

    await userEvent.click(screen.getByRole('button', { name: 'Guardar políticas' }))

    await waitFor(() => {
      expect(screen.getByLabelText(/^Zona horaria/)).toHaveAccessibleDescription(
        /Selecciona una zona horaria válida/,
      )
    })
  })

  it('tells when the policies could not be saved for another reason', async () => {
    mockApi(
      handlerWith(() => {
        throw apiFailure(500, 'internal_error', 'Ocurrió un error inesperado')
      }),
    )
    await openPage()

    await userEvent.click(screen.getByRole('button', { name: 'Guardar políticas' }))

    expect(await screen.findByText('No se pudieron guardar las políticas')).toBeInTheDocument()
  })
})

describe('the time zone picker', () => {
  beforeEach(() => {
    signInAsManager()
  })
  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  it('lists the zones of Mexico first, then the rest of the world', async () => {
    mockApi(handlerWith(() => policiesSummary()))
    await openPage()

    const options = within(screen.getByLabelText(/^Zona horaria/)).getAllByRole('option')

    expect(options[0]).toHaveValue('America/Mexico_City')
    expect(options.slice(0, 5).map((option) => option.getAttribute('value'))).toEqual([
      'America/Mexico_City',
      'America/Cancun',
      'America/Merida',
      'America/Monterrey',
      'America/Chihuahua',
    ])
    const values = options.map((option) => option.getAttribute('value'))
    expect(values.indexOf('America/Bahia_Banderas')).toBeLessThan(values.indexOf('Africa/Abidjan'))
    expect(values).toContain('Europe/Madrid')
  })

  it('narrows the list as the user searches, ignoring accents, and keeps the chosen zone', async () => {
    mockApi(handlerWith(() => policiesSummary()))
    await openPage()

    await userEvent.type(screen.getByLabelText('Buscar zona horaria'), 'cancún')

    const values = within(screen.getByLabelText(/^Zona horaria/))
      .getAllByRole('option')
      .map((option) => option.getAttribute('value'))
    expect(values).toEqual(['America/Mexico_City', 'America/Cancun'])
    expect(screen.getByLabelText(/^Zona horaria/)).toHaveValue('America/Mexico_City')
    expect(screen.getByText('1 zona coincide con la búsqueda.')).toBeInTheDocument()
  })

  it('finds a zone by its IANA name and lets the manager choose it', async () => {
    mockApi(handlerWith(() => policiesSummary()))
    await openPage()
    const user = userEvent.setup()

    await user.type(screen.getByLabelText('Buscar zona horaria'), 'madrid')
    await user.selectOptions(screen.getByLabelText(/^Zona horaria/), 'Europe/Madrid')

    expect(screen.getByLabelText(/^Zona horaria/)).toHaveValue('Europe/Madrid')
  })

  it('says when nothing matches', async () => {
    mockApi(handlerWith(() => policiesSummary()))
    await openPage()

    await userEvent.type(screen.getByLabelText('Buscar zona horaria'), 'zzzz')

    expect(screen.getByText('0 zonas coinciden con la búsqueda.')).toBeInTheDocument()
  })
})
