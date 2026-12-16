import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { hotelSessionStore } from '../../shared/auth'
import { apiFailure, mockApi, signInAsManager } from '../../shared/testing/api-test-helpers'
import { Component as RoomsPage } from './RoomsPage'
import { renderWithProviders, roomSummary, roomsApi } from './rooms-test-helpers'

const R101 = roomSummary({ id: 1, code: '101' })
const SUITE = roomSummary({
  id: 2,
  code: 'Suite 1',
  location: { id: 2, name: 'Torre Norte' },
  status: 'occupied',
})
const LOFT = roomSummary({
  id: 3,
  code: 'Loft A',
  room_type: { id: 2, name: 'Loft', category: 'apartment' },
  status: 'dirty',
})
const CLOSED = roomSummary({ id: 4, code: '999', is_active: false, status: 'out_of_service' })

function rowOf(code: string): HTMLElement {
  return screen.getByRole('row', { name: new RegExp(code) })
}

describe('RoomsPage list', () => {
  beforeEach(() => {
    signInAsManager()
  })
  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  it('asks for every room, the inactive ones included, and shows the columns of the criterion', async () => {
    const api = mockApi(roomsApi({ rooms: [R101, SUITE, LOFT, CLOSED] }))

    renderWithProviders(<RoomsPage />)

    expect(screen.getByRole('heading', { level: 1, name: 'Habitaciones' })).toBeInTheDocument()
    await screen.findByText('Suite 1')
    expect(api).toHaveBeenCalledWith('/habitaciones?include_inactive=true')
    expect(screen.getAllByRole('columnheader').map((header) => header.textContent)).toEqual([
      'Número o nombre',
      'Locación',
      'Tipo',
      'Estado',
      'Activa',
      'Acciones',
    ])
    const first = within(rowOf('101'))
    expect(first.getByText('Centro')).toBeInTheDocument()
    expect(first.getByText('Doble')).toBeInTheDocument()
    expect(first.getByText('Disponible')).toBeInTheDocument()
    expect(first.getByText('Activa')).toBeInTheDocument()
    expect(within(rowOf('Suite 1')).getByText('Ocupada')).toBeInTheDocument()
    expect(within(rowOf('Suite 1')).getByText('Torre Norte')).toBeInTheDocument()
    expect(within(rowOf('Loft A')).getByText('Sucia')).toBeInTheDocument()
    const closed = within(rowOf('999'))
    expect(closed.getByText('Fuera de servicio')).toBeInTheDocument()
    expect(closed.getByText('Inactiva')).toBeInTheDocument()
  })

  it('marks an apartment with «Departamento» and a regular room with nothing', async () => {
    mockApi(roomsApi({ rooms: [R101, LOFT] }))
    renderWithProviders(<RoomsPage />)
    await screen.findByText('Loft A')

    expect(within(rowOf('Loft A')).getByText('Departamento')).toBeInTheDocument()
    expect(within(rowOf('101')).queryByText('Departamento')).not.toBeInTheDocument()
  })

  it('links back to the Configuración hub', async () => {
    mockApi(roomsApi({ rooms: [R101] }))
    renderWithProviders(<RoomsPage />)
    await screen.findByText('101')

    const breadcrumb = screen.getByRole('navigation', { name: 'Ruta de navegación' })
    expect(within(breadcrumb).getByRole('link', { name: 'Configuración' })).toHaveAttribute(
      'href',
      '/configuracion',
    )
    expect(within(breadcrumb).getByText('Habitaciones')).toHaveAttribute('aria-current', 'page')
  })

  it('filters by location and by type', async () => {
    mockApi(roomsApi({ rooms: [R101, SUITE, LOFT] }))
    renderWithProviders(<RoomsPage />)
    await screen.findByText('Suite 1')

    await userEvent.selectOptions(screen.getByLabelText('Locación'), 'Torre Norte')
    expect(screen.getByText('Suite 1')).toBeInTheDocument()
    expect(screen.queryByText('101')).not.toBeInTheDocument()

    await userEvent.selectOptions(screen.getByLabelText('Locación'), 'Todas')
    await userEvent.selectOptions(screen.getByLabelText('Tipo'), 'Loft')
    expect(screen.getByText('Loft A')).toBeInTheDocument()
    expect(screen.queryByText('Suite 1')).not.toBeInTheDocument()
  })

  it('filters by operational status and by active or inactive', async () => {
    mockApi(roomsApi({ rooms: [R101, SUITE, CLOSED] }))
    renderWithProviders(<RoomsPage />)
    await screen.findByText('Suite 1')

    await userEvent.selectOptions(screen.getByLabelText('Estado'), 'Ocupada')
    expect(screen.getByText('Suite 1')).toBeInTheDocument()
    expect(screen.queryByText('101')).not.toBeInTheDocument()

    await userEvent.selectOptions(screen.getByLabelText('Estado'), 'Todos')
    await userEvent.selectOptions(screen.getByLabelText('Activa'), 'Inactivas')
    expect(screen.getByText('999')).toBeInTheDocument()
    expect(screen.queryByText('Suite 1')).not.toBeInTheDocument()
  })

  it('offers every location and type in the filters, closed ones included', async () => {
    mockApi(roomsApi({ rooms: [R101] }))
    renderWithProviders(<RoomsPage />)
    await screen.findByText('101')

    const locations = within(screen.getByLabelText('Locación'))
    await locations.findByRole('option', { name: 'Cerrada' })
    expect(locations.getAllByRole('option').map((option) => option.textContent)).toEqual([
      'Todas',
      'Centro',
      'Torre Norte',
      'Cerrada',
    ])
    expect(
      within(screen.getByLabelText('Tipo'))
        .getAllByRole('option')
        .map((option) => option.textContent),
    ).toEqual(['Todos', 'Doble', 'Loft', 'Antiguo'])
  })

  it('says so when the filters hide every room', async () => {
    mockApi(roomsApi({ rooms: [R101] }))
    renderWithProviders(<RoomsPage />)
    await screen.findByText('101')

    await userEvent.selectOptions(screen.getByLabelText('Estado'), 'Sucia')

    expect(await screen.findByText('Ninguna habitación coincide con los filtros')).toBeInTheDocument()
  })

  it('invites the manager to register the first room when there are none', async () => {
    mockApi(roomsApi({ rooms: [] }))
    renderWithProviders(<RoomsPage />)

    expect(await screen.findByText('Aún no hay habitaciones')).toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: 'Nueva habitación' })).toHaveLength(2)
  })

  it('shows an error with «Reintentar» that loads again', async () => {
    let fail = true
    const healthy = roomsApi({ rooms: [R101] })
    mockApi((path, init) => {
      if (fail && path.startsWith('/habitaciones')) {
        throw apiFailure(500, 'internal_error', 'Ocurrió un error inesperado')
      }
      return healthy(path, init)
    })
    renderWithProviders(<RoomsPage />)

    const retry = await screen.findByRole('button', { name: 'Reintentar' })
    fail = false
    await userEvent.click(retry)

    expect(await screen.findByText('101')).toBeInTheDocument()
  })

  it('gives each action an icon button with its full accessible name', async () => {
    mockApi(roomsApi({ rooms: [R101, CLOSED] }))
    renderWithProviders(<RoomsPage />)
    await screen.findByText('101')

    expect(
      within(rowOf('101')).getByRole('button', { name: 'Editar 101 de Centro' }),
    ).toBeVisible()
    expect(
      within(rowOf('101')).getByRole('button', { name: 'Desactivar 101 de Centro' }),
    ).toBeVisible()
    expect(within(rowOf('101')).queryByRole('button', { name: /Reactivar/ })).not.toBeInTheDocument()
    expect(
      within(rowOf('999')).getByRole('button', { name: 'Reactivar 999 de Centro' }),
    ).toBeVisible()
    expect(within(rowOf('999')).queryByRole('button', { name: /Desactivar/ })).not.toBeInTheDocument()
  })
})
