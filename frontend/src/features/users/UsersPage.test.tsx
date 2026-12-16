import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { hotelSessionStore } from '../../shared/auth'
import { Component as UsersPage } from './UsersPage'
import { apiFailure, mockApi, signInAsManager } from '../../shared/testing/api-test-helpers'
import {
  renderWithProviders,
  userPage,
  userSummary,
} from './users-test-helpers'

const ACTIVE_RECEPTIONIST = userSummary({
  id: 2,
  full_name: 'Bea Ramírez',
  email: 'bea@hotel.mx',
  role: 'receptionist',
  last_login_at: '2026-03-01T15:30:00Z',
})
const HOUSEKEEPER = userSummary({
  id: 3,
  full_name: 'Rosa Limpia',
  email: 'rosa@hotel.mx',
  role: 'housekeeping',
  location: { id: 7, name: 'Torre Norte' },
})
const PENDING = userSummary({
  id: 4,
  full_name: 'Luis Pendiente',
  email: 'luis@hotel.mx',
  role: 'receptionist',
  pending_activation: true,
})
const INACTIVE = userSummary({
  id: 5,
  full_name: 'Iván Inactivo',
  email: 'ivan@hotel.mx',
  role: 'receptionist',
  is_active: false,
})

function rowOf(name: string): HTMLElement {
  return screen.getByRole('row', { name: new RegExp(name) })
}

describe('UsersPage list', () => {
  beforeEach(() => {
    signInAsManager()
  })
  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  it('shows name, email, role in Spanish, location only for housekeeping, status and last access', async () => {
    mockApi(() => userPage([ACTIVE_RECEPTIONIST, HOUSEKEEPER, PENDING, INACTIVE]))

    renderWithProviders(<UsersPage />)

    expect(screen.getByRole('heading', { level: 1, name: 'Usuarios' })).toBeInTheDocument()
    await screen.findByText('Bea Ramírez')
    expect(
      screen.getAllByRole('columnheader').map((header) => header.textContent),
    ).toEqual(['Nombre', 'Correo', 'Rol', 'Locación', 'Estado', 'Último acceso', 'Acciones'])
    const bea = within(rowOf('Bea Ramírez'))
    expect(bea.getByText('bea@hotel.mx')).toBeInTheDocument()
    expect(bea.getByText('Recepcionista')).toBeInTheDocument()
    expect(bea.getByText('Activo')).toBeInTheDocument()
    // Last access in the time zone of the hotel (UTC-6 in March).
    expect(bea.getByText('1 mar 2026, 09:30')).toBeInTheDocument()
    const rosa = within(rowOf('Rosa Limpia'))
    expect(rosa.getByText('Personal de limpieza')).toBeInTheDocument()
    expect(rosa.getByText('Torre Norte')).toBeInTheDocument()
    expect(within(rowOf('Bea Ramírez')).queryByText('Torre Norte')).not.toBeInTheDocument()
    expect(within(rowOf('Iván Inactivo')).getByText('Inactivo')).toBeInTheDocument()
  })

  it('marks the users who have not defined a password and offers to resend only to them', async () => {
    mockApi(() => userPage([ACTIVE_RECEPTIONIST, PENDING]))

    renderWithProviders(<UsersPage />)

    const pending = within(await screen.findByRole('row', { name: /Luis Pendiente/ }))
    expect(pending.getByText('Pendiente de activar')).toBeInTheDocument()
    expect(pending.getByRole('button', { name: /Reenviar invitación/ })).toBeInTheDocument()
    expect(
      within(rowOf('Bea Ramírez')).queryByRole('button', { name: /Reenviar invitación/ }),
    ).not.toBeInTheDocument()
  })

  it('asks the API for the filters of role and status and goes back to the first page', async () => {
    const api = mockApi(() => userPage([ACTIVE_RECEPTIONIST]))
    renderWithProviders(<UsersPage />)
    await screen.findByText('Bea Ramírez')
    const user = userEvent.setup()

    await user.selectOptions(screen.getByRole('combobox', { name: 'Rol' }), 'housekeeping')
    await user.selectOptions(screen.getByRole('combobox', { name: 'Estado' }), 'pending')

    await waitFor(() => {
      expect(api).toHaveBeenLastCalledWith(
        '/usuarios?page=1&page_size=10&role=housekeeping&status=pending',
      )
    })
  })

  it('paginates with the API', async () => {
    const api = mockApi((path) =>
      userPage([ACTIVE_RECEPTIONIST], { total: 23, page: path.includes('page=2') ? 2 : 1 }),
    )
    renderWithProviders(<UsersPage />)
    await screen.findByText('Bea Ramírez')
    expect(screen.getByText('Mostrando 1–10 de 23')).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: /Siguiente/ }))

    await waitFor(() => {
      expect(api).toHaveBeenLastCalledWith('/usuarios?page=2&page_size=10')
    })
  })

  it('shows the loading state, then the empty state of an hotel without users', async () => {
    mockApi(() => userPage([]))

    renderWithProviders(<UsersPage />)

    expect(screen.getByRole('status')).toBeInTheDocument()
    expect(await screen.findByText('Aún no hay usuarios')).toBeInTheDocument()
  })

  it('tells that no user matches the filters', async () => {
    mockApi((path) => (path.includes('role=') ? userPage([]) : userPage([ACTIVE_RECEPTIONIST])))
    renderWithProviders(<UsersPage />)
    await screen.findByText('Bea Ramírez')

    await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Rol' }), 'manager')

    expect(await screen.findByText('Ningún usuario coincide con los filtros')).toBeInTheDocument()
    expect(screen.getByRole('combobox', { name: 'Rol' })).toBeInTheDocument()
  })

  it('links every name to the detail page of the user', async () => {
    mockApi(() => userPage([ACTIVE_RECEPTIONIST, HOUSEKEEPER]))
    renderWithProviders(<UsersPage />)

    expect(await screen.findByRole('link', { name: 'Bea Ramírez' })).toHaveAttribute(
      'href',
      '/config/usuarios/2',
    )
    expect(screen.getByRole('link', { name: 'Rosa Limpia' })).toHaveAttribute(
      'href',
      '/config/usuarios/3',
    )
  })

  it('shows the error state with «Reintentar» and recovers', async () => {
    let fails = true
    mockApi(() => {
      if (fails) throw apiFailure(500, 'internal_error', 'Ocurrió un error inesperado')
      return userPage([ACTIVE_RECEPTIONIST])
    })
    renderWithProviders(<UsersPage />)

    expect(await screen.findByText('No se pudo cargar la información')).toBeInTheDocument()
    fails = false
    await userEvent.click(screen.getByRole('button', { name: 'Reintentar' }))

    expect(await screen.findByText('Bea Ramírez')).toBeInTheDocument()
  })
})
