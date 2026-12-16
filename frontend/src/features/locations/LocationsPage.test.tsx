import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { hotelSessionStore } from '../../shared/auth'
import { apiFailure, mockApi, signInAsManager } from '../../shared/testing/api-test-helpers'
import { Component as LocationsPage } from './LocationsPage'
import { locationSummary, renderWithProviders } from './locations-test-helpers'

const CENTRO = locationSummary({
  id: 1,
  name: 'Centro',
  address: 'Calle Hidalgo 12, Centro',
  active_rooms_count: 12,
})
const PLAYA = locationSummary({
  id: 2,
  name: 'Playa',
  address: 'Av. del Mar 5',
  active_rooms_count: 0,
})
const ANTIGUA = locationSummary({
  id: 3,
  name: 'Antigua',
  address: 'Callejón 9',
  is_active: false,
})

function rowOf(name: string): HTMLElement {
  return screen.getByRole('row', { name: new RegExp(name) })
}

describe('LocationsPage list', () => {
  beforeEach(() => {
    signInAsManager()
  })
  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  it('asks for every location, the inactive ones included, and shows name, address, active rooms and status', async () => {
    const api = mockApi(() => [CENTRO, PLAYA, ANTIGUA])

    renderWithProviders(<LocationsPage />)

    expect(screen.getByRole('heading', { level: 1, name: 'Locaciones' })).toBeInTheDocument()
    await screen.findByText('Calle Hidalgo 12, Centro')
    expect(api).toHaveBeenCalledWith('/locaciones?include_inactive=true')
    expect(screen.getAllByRole('columnheader').map((header) => header.textContent)).toEqual([
      'Nombre',
      'Dirección',
      'Habitaciones activas',
      'Estado',
      'Acciones',
    ])
    const centro = within(rowOf('Centro'))
    expect(centro.getByText('12')).toBeInTheDocument()
    expect(centro.getByText('Activa')).toBeInTheDocument()
    expect(within(rowOf('Antigua')).getByText('Inactiva')).toBeInTheDocument()
  })

  it('links back to the Configuración hub', async () => {
    mockApi(() => [CENTRO])
    renderWithProviders(<LocationsPage />)
    await screen.findByText('Centro')

    const breadcrumb = screen.getByRole('navigation', { name: 'Ruta de navegación' })
    expect(within(breadcrumb).getByRole('link', { name: 'Configuración' })).toHaveAttribute(
      'href',
      '/configuracion',
    )
    expect(within(breadcrumb).getByText('Locaciones')).toHaveAttribute('aria-current', 'page')
  })

  it('filters by status', async () => {
    mockApi(() => [CENTRO, PLAYA, ANTIGUA])
    renderWithProviders(<LocationsPage />)
    await screen.findByText('Centro')

    await userEvent.selectOptions(screen.getByLabelText('Estado'), 'Inactivas')
    expect(screen.queryByText('Centro')).not.toBeInTheDocument()
    expect(screen.getByText('Antigua')).toBeInTheDocument()

    await userEvent.selectOptions(screen.getByLabelText('Estado'), 'Activas')
    expect(screen.getByText('Centro')).toBeInTheDocument()
    expect(screen.queryByText('Antigua')).not.toBeInTheDocument()
  })

  it('says so when the filter hides every location', async () => {
    mockApi(() => [CENTRO])
    renderWithProviders(<LocationsPage />)
    await screen.findByText('Centro')

    await userEvent.selectOptions(screen.getByLabelText('Estado'), 'Inactivas')

    expect(await screen.findByText('Ninguna locación coincide con el filtro')).toBeInTheDocument()
  })

  it('invites the manager to create the first location when there are none', async () => {
    mockApi(() => [])
    renderWithProviders(<LocationsPage />)

    expect(await screen.findByText('Aún no hay locaciones')).toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: 'Nueva locación' })).toHaveLength(2)
  })

  it('shows loading, then an error with «Reintentar» that loads again', async () => {
    let fail = true
    mockApi(() => {
      if (fail) throw apiFailure(500, 'internal_error', 'Ocurrió un error inesperado')
      return [CENTRO]
    })
    renderWithProviders(<LocationsPage />)

    const retry = await screen.findByRole('button', { name: 'Reintentar' })
    fail = false
    await userEvent.click(retry)

    expect(await screen.findByText('Centro')).toBeInTheDocument()
  })

  it('gives each action an icon button with its full accessible name', async () => {
    mockApi(() => [CENTRO, ANTIGUA])
    renderWithProviders(<LocationsPage />)
    await screen.findByText('Centro')

    expect(within(rowOf('Centro')).getByRole('button', { name: 'Editar Centro' })).toBeVisible()
    expect(within(rowOf('Centro')).getByRole('button', { name: 'Desactivar Centro' })).toBeVisible()
    expect(within(rowOf('Centro')).queryByRole('button', { name: /Reactivar/ })).not.toBeInTheDocument()
    expect(within(rowOf('Antigua')).getByRole('button', { name: 'Reactivar Antigua' })).toBeVisible()
    expect(within(rowOf('Antigua')).queryByRole('button', { name: /Desactivar/ })).not.toBeInTheDocument()
  })
})
