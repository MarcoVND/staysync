import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { hotelSessionStore } from '../../shared/auth'
import { apiFailure, mockApi, signInAsManager } from '../../shared/testing/api-test-helpers'
import { Component as RoomTypesPage } from './RoomTypesPage'
import { capacityLabel } from './room-type-format'
import { renderWithProviders, roomTypeSummary } from './room-types-test-helpers'

const DOBLE = roomTypeSummary({ id: 1, name: 'Doble', rooms_count: 8, active_rooms_count: 8 })
const SUITE = roomTypeSummary({
  id: 2,
  name: 'Suite',
  category: 'apartment',
  included_capacity: 1,
  max_capacity: 3,
  base_price: '1250.5',
  extra_person_price: '0.00',
  rooms_count: 1,
})
const ANTIGUO = roomTypeSummary({ id: 3, name: 'Antiguo', is_active: false })

function rowOf(name: string): HTMLElement {
  return screen.getByRole('row', { name: new RegExp(name) })
}

describe('RoomTypesPage list', () => {
  beforeEach(() => {
    signInAsManager()
  })
  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  it('asks for every type, the inactive ones included, and shows every column of the criterion', async () => {
    const api = mockApi(() => [DOBLE, SUITE, ANTIGUO])

    renderWithProviders(<RoomTypesPage />)

    expect(screen.getByRole('heading', { level: 1, name: 'Tipos de habitación' })).toBeInTheDocument()
    await screen.findByText('Doble')
    expect(api).toHaveBeenCalledWith('/tipos-habitacion?include_inactive=true')
    expect(screen.getAllByRole('columnheader').map((header) => header.textContent)).toEqual([
      'Nombre',
      'Categoría',
      'Capacidad',
      'Precio base',
      'Persona extra',
      'Habitaciones',
      'Estado',
      'Acciones',
    ])
    const doble = within(rowOf('Doble'))
    expect(doble.getByText('Habitación')).toBeInTheDocument()
    expect(doble.getByText('2 incluidas · máx. 4')).toBeInTheDocument()
    expect(doble.getByText('$850.00')).toBeInTheDocument()
    expect(doble.getByText('$150.00')).toBeInTheDocument()
    expect(doble.getByText('8')).toBeInTheDocument()
    expect(doble.getByText('Activo')).toBeInTheDocument()
    const suite = within(rowOf('Suite'))
    expect(suite.getByText('Departamento')).toBeInTheDocument()
    expect(suite.getByText('1 incluida · máx. 3')).toBeInTheDocument()
    expect(suite.getByText('$1,250.50')).toBeInTheDocument()
    expect(within(rowOf('Antiguo')).getByText('Inactivo')).toBeInTheDocument()
  })

  it('writes the capacity with the singular and the plural', () => {
    expect(capacityLabel({ included_capacity: 1, max_capacity: 2 })).toBe('1 incluida · máx. 2')
    expect(capacityLabel({ included_capacity: 2, max_capacity: 4 })).toBe('2 incluidas · máx. 4')
  })

  it('links back to the Configuración hub', async () => {
    mockApi(() => [DOBLE])
    renderWithProviders(<RoomTypesPage />)
    await screen.findByText('Doble')

    const breadcrumb = screen.getByRole('navigation', { name: 'Ruta de navegación' })
    expect(within(breadcrumb).getByRole('link', { name: 'Configuración' })).toHaveAttribute(
      'href',
      '/configuracion',
    )
    expect(within(breadcrumb).getByText('Tipos de habitación')).toHaveAttribute(
      'aria-current',
      'page',
    )
  })

  it('filters by category and by status', async () => {
    mockApi(() => [DOBLE, SUITE, ANTIGUO])
    renderWithProviders(<RoomTypesPage />)
    await screen.findByText('Doble')

    await userEvent.selectOptions(screen.getByLabelText('Categoría'), 'Departamento')
    expect(screen.queryByText('Doble')).not.toBeInTheDocument()
    expect(screen.getByText('Suite')).toBeInTheDocument()

    await userEvent.selectOptions(screen.getByLabelText('Categoría'), 'Todas')
    await userEvent.selectOptions(screen.getByLabelText('Estado'), 'Inactivos')
    expect(screen.getByText('Antiguo')).toBeInTheDocument()
    expect(screen.queryByText('Suite')).not.toBeInTheDocument()
  })

  it('says so when the filters hide every type', async () => {
    mockApi(() => [DOBLE])
    renderWithProviders(<RoomTypesPage />)
    await screen.findByText('Doble')

    await userEvent.selectOptions(screen.getByLabelText('Categoría'), 'Departamento')

    expect(await screen.findByText('Ningún tipo coincide con los filtros')).toBeInTheDocument()
  })

  it('invites the manager to create the first type when there are none', async () => {
    mockApi(() => [])
    renderWithProviders(<RoomTypesPage />)

    expect(await screen.findByText('Aún no hay tipos de habitación')).toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: 'Nuevo tipo' })).toHaveLength(2)
  })

  it('shows an error with «Reintentar» that loads again', async () => {
    let fail = true
    mockApi(() => {
      if (fail) throw apiFailure(500, 'internal_error', 'Ocurrió un error inesperado')
      return [DOBLE]
    })
    renderWithProviders(<RoomTypesPage />)

    const retry = await screen.findByRole('button', { name: 'Reintentar' })
    fail = false
    await userEvent.click(retry)

    expect(await screen.findByText('Doble')).toBeInTheDocument()
  })

  it('gives each action an icon button with its full accessible name', async () => {
    mockApi(() => [DOBLE, ANTIGUO])
    renderWithProviders(<RoomTypesPage />)
    await screen.findByText('Doble')

    expect(within(rowOf('Doble')).getByRole('button', { name: 'Editar Doble' })).toBeVisible()
    expect(within(rowOf('Doble')).getByRole('button', { name: 'Desactivar Doble' })).toBeVisible()
    expect(within(rowOf('Doble')).queryByRole('button', { name: /Reactivar/ })).not.toBeInTheDocument()
    expect(within(rowOf('Antiguo')).getByRole('button', { name: 'Reactivar Antiguo' })).toBeVisible()
    expect(within(rowOf('Antiguo')).queryByRole('button', { name: /Desactivar/ })).not.toBeInTheDocument()
  })
})
