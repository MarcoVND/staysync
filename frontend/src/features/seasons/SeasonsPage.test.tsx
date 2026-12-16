import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { hotelSessionStore } from '../../shared/auth'
import { apiFailure, mockApi, signInAsManager } from '../../shared/testing/api-test-helpers'
import { Component as SeasonsPage, CHANGES_SCOPE_MESSAGE } from './SeasonsPage'
import { currentYearIn } from './season-timeline'
import { renderWithProviders, seasonsApi, seasonSummary } from './seasons-test-helpers'

const YEAR = currentYearIn('America/Mexico_City')
const EASTER = seasonSummary({
  id: 1,
  name: 'Semana Santa',
  start_date: `${YEAR}-03-29`,
  end_date: `${YEAR}-04-05`,
  priority: 5,
  rates: [{ room_type_id: 1, price_per_night: '1200.00' }],
})
const SUMMER = seasonSummary({
  id: 2,
  name: 'Verano',
  start_date: `${YEAR}-07-01`,
  end_date: `${YEAR}-08-31`,
  priority: 1,
})
const OLD = seasonSummary({
  id: 3,
  name: 'Antigua',
  start_date: `${YEAR}-01-10`,
  end_date: `${YEAR}-01-20`,
  is_active: false,
})

function rowOf(name: string): HTMLElement {
  return screen.getByRole('row', { name: new RegExp(name) })
}

describe('SeasonsPage list', () => {
  beforeEach(() => {
    signInAsManager()
  })
  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  it('asks for every season, the inactive ones included, and shows the columns of the list', async () => {
    const api = mockApi(seasonsApi([EASTER, SUMMER, OLD]))

    renderWithProviders(<SeasonsPage />)

    expect(screen.getByRole('heading', { level: 1, name: 'Temporadas' })).toBeInTheDocument()
    await screen.findByRole('row', { name: /Semana Santa/ })
    expect(api).toHaveBeenCalledWith('/temporadas?include_inactive=true')
    expect(screen.getAllByRole('columnheader').map((header) => header.textContent)).toEqual([
      'Nombre',
      'Fechas',
      'Prioridad',
      'Precios',
      'Estado',
      'Acciones',
    ])
    const easter = within(rowOf('Semana Santa'))
    expect(easter.getByText(`29 mar ${YEAR} – 5 abr ${YEAR}`)).toBeInTheDocument()
    expect(easter.getByText('5')).toBeInTheDocument()
    expect(easter.getByText('1 de 2 tipos')).toBeInTheDocument()
    expect(easter.getByText('Activa')).toBeInTheDocument()
    expect(within(rowOf('Verano')).getByText('Precio base en todos')).toBeInTheDocument()
    expect(within(rowOf('Antigua')).getByText('Inactiva')).toBeInTheDocument()
  })

  it('says that the changes apply only to new reservations', async () => {
    mockApi(seasonsApi([EASTER]))
    renderWithProviders(<SeasonsPage />)
    await screen.findByRole('row', { name: /Semana Santa/ })

    expect(screen.getByText(new RegExp(CHANGES_SCOPE_MESSAGE))).toBeInTheDocument()
  })

  it('links back to the Configuración hub', async () => {
    mockApi(seasonsApi([EASTER]))
    renderWithProviders(<SeasonsPage />)
    await screen.findByRole('row', { name: /Semana Santa/ })

    const breadcrumb = screen.getByRole('navigation', { name: 'Ruta de navegación' })
    expect(within(breadcrumb).getByRole('link', { name: 'Configuración' })).toHaveAttribute(
      'href',
      '/configuracion',
    )
    expect(within(breadcrumb).getByText('Temporadas')).toHaveAttribute('aria-current', 'page')
  })

  it('filters by status', async () => {
    mockApi(seasonsApi([EASTER, OLD]))
    renderWithProviders(<SeasonsPage />)
    await screen.findByRole('row', { name: /Semana Santa/ })

    await userEvent.selectOptions(screen.getByLabelText('Estado'), 'Inactivas')

    expect(screen.queryByRole('row', { name: /Semana Santa/ })).not.toBeInTheDocument()
    expect(screen.getByRole('row', { name: /Antigua/ })).toBeInTheDocument()
  })

  it('invites the manager to create the first season when there are none', async () => {
    mockApi(seasonsApi([]))
    renderWithProviders(<SeasonsPage />)

    expect(await screen.findByText('Aún no hay temporadas')).toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: 'Nueva temporada' })).toHaveLength(2)
  })

  it('shows an error with «Reintentar» that loads again', async () => {
    let fail = true
    mockApi((path) => {
      if (fail) throw apiFailure(500, 'internal_error', 'Ocurrió un error inesperado')
      return seasonsApi([EASTER])(path)
    })
    renderWithProviders(<SeasonsPage />)

    const retry = await screen.findByRole('button', { name: 'Reintentar' })
    fail = false
    await userEvent.click(retry)

    expect(await screen.findByRole('row', { name: /Semana Santa/ })).toBeInTheDocument()
  })

  it('gives each action an icon button with its full accessible name', async () => {
    mockApi(seasonsApi([EASTER, OLD]))
    renderWithProviders(<SeasonsPage />)
    await screen.findByRole('row', { name: /Semana Santa/ })

    expect(within(rowOf('Semana Santa')).getByRole('button', { name: 'Editar Semana Santa' })).toBeVisible()
    expect(
      within(rowOf('Semana Santa')).getByRole('button', { name: 'Desactivar Semana Santa' }),
    ).toBeVisible()
    expect(within(rowOf('Antigua')).getByRole('button', { name: 'Reactivar Antigua' })).toBeVisible()
    expect(within(rowOf('Antigua')).queryByRole('button', { name: /Desactivar/ })).not.toBeInTheDocument()
  })
})

describe('SeasonsPage overlaps and timeline', () => {
  const PUENTE = seasonSummary({
    id: 4,
    name: 'Puente',
    start_date: `${YEAR}-04-03`,
    end_date: `${YEAR}-04-10`,
    priority: 2,
    overlapping_seasons: [
      {
        id: 1,
        name: 'Semana Santa',
        start_date: `${YEAR}-03-29`,
        end_date: `${YEAR}-04-05`,
        priority: 5,
      },
    ],
  })
  const EASTER_OVERLAPPED = {
    ...EASTER,
    overlapping_seasons: [
      {
        id: 4,
        name: 'Puente',
        start_date: `${YEAR}-04-03`,
        end_date: `${YEAR}-04-10`,
        priority: 2,
      },
    ],
  }

  beforeEach(() => {
    signInAsManager()
  })
  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  it('warns, without blocking, about each pair of seasons that overlap, once', async () => {
    mockApi(seasonsApi([EASTER_OVERLAPPED, PUENTE]))
    renderWithProviders(<SeasonsPage />)

    const notice = (await screen.findByText('Hay temporadas que se traslapan')).closest('[role="status"]')
    expect(notice).not.toBeNull()
    const pairs = within(notice as HTMLElement).getAllByRole('listitem')
    expect(pairs).toHaveLength(1)
    expect(pairs[0]).toHaveTextContent('«Semana Santa»')
    expect(pairs[0]).toHaveTextContent('«Puente»')
    // The page keeps working: the list and the actions are there.
    expect(screen.getByRole('button', { name: 'Editar Puente' })).toBeEnabled()
  })

  it('does not warn when no season overlaps', async () => {
    mockApi(seasonsApi([EASTER, SUMMER]))
    renderWithProviders(<SeasonsPage />)
    await screen.findByRole('row', { name: /Semana Santa/ })

    expect(screen.queryByText('Hay temporadas que se traslapan')).not.toBeInTheDocument()
  })

  it('draws the active seasons of the year as a text list, naming who each one overlaps', async () => {
    mockApi(seasonsApi([EASTER_OVERLAPPED, PUENTE, SUMMER, OLD]))
    renderWithProviders(<SeasonsPage />)

    const list = await screen.findByRole('list', { name: `Temporadas activas de ${YEAR}` })
    const items = within(list).getAllByRole('listitem')
    expect(items.map((item) => item.querySelector('span')?.textContent)).toEqual([
      'Semana Santa',
      'Puente',
      'Verano',
    ])
    expect(items[0]).toHaveTextContent('Prioridad 5')
    expect(items[0]).toHaveTextContent('Se traslapa con Puente')
    expect(items[1]).toHaveTextContent('Se traslapa con Semana Santa')
    expect(items[2]).not.toHaveTextContent('Se traslapa')
    expect(within(list).queryByText('Antigua')).not.toBeInTheDocument() // inactive: it does not apply
  })

  it('changes the year of the timeline with the selector', async () => {
    mockApi(seasonsApi([EASTER]))
    renderWithProviders(<SeasonsPage />)
    await screen.findByRole('list', { name: `Temporadas activas de ${YEAR}` })

    await userEvent.selectOptions(screen.getByLabelText('Año'), String(YEAR + 1))

    expect(screen.getByText(`No hay temporadas activas en ${YEAR + 1}.`)).toBeInTheDocument()
  })
})
