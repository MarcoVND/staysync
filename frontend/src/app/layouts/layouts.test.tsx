import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { notificationPage } from '../../features/notifications/notifications-test-helpers'
import { hotelSessionStore, type HotelUser } from '../../shared/auth'
import { ToastProvider } from '../../shared/design-system'
import { mockApi } from '../../shared/testing/api-test-helpers'
import { mockMatchMedia } from '../../test/match-media'
import { Component as PrivateLayout } from './PrivateLayout'
import { DEFAULT_SHELL_DATA, ShellDataContext, type ShellData } from './shell-data'

function userWithRole(role: HotelUser['role']): HotelUser {
  return {
    id: 1,
    full_name: 'Ana López',
    email: 'ana@hotel.mx',
    role,
    location_id: null,
    location: null,
    hotel_name: 'Hotel Real del Gorrión',
    hotel_timezone: 'America/Mexico_City',
    home_module: '/',
    modules: [],
  }
}

function renderPrivateLayout(role: HotelUser['role'], shellData: ShellData = DEFAULT_SHELL_DATA) {
  hotelSessionStore.setSession({ accessToken: 'token', user: userWithRole(role) })
  const router = createMemoryRouter(
    [{ Component: PrivateLayout, children: [{ path: '/', element: <h1>Pantalla</h1> }] }],
    { initialEntries: ['/'] },
  )
  render(
    <ShellDataContext value={shellData}>
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <ToastProvider>
        <RouterProvider router={router} />
      </ToastProvider>
      </QueryClientProvider>
    </ShellDataContext>,
  )
}

describe('private layouts', () => {
  beforeEach(() => {
    mockMatchMedia(true) // desktop
    mockApi(() => null) // no open cash shift
  })

  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  it('shows the manager the side navigation with every module and the hotel name', () => {
    renderPrivateLayout('manager')

    const navigation = screen.getByRole('navigation', { name: 'Navegación principal' })
    expect(within(navigation).getAllByRole('link')).toHaveLength(11)
    expect(within(navigation).getByRole('link', { name: 'Reportes' })).toBeInTheDocument()
    expect(screen.getByText('Hotel Real del Gorrión')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Pantalla' })).toBeInTheDocument()
  })

  it('shows the hotel name in the top bar', () => {
    renderPrivateLayout('receptionist')

    const topBar = screen.getByText('Hotel Real del Gorrión').closest('header')
    expect(topBar).not.toBeNull()
    expect(within(topBar as HTMLElement).getByRole('button', { name: /Menú de usuario/ })).toBeInTheDocument()
  })

  it('hides Reportes and Configuración from the receptionist', () => {
    renderPrivateLayout('receptionist')

    const navigation = screen.getByRole('navigation', { name: 'Navegación principal' })
    expect(within(navigation).queryByRole('link', { name: 'Reportes' })).not.toBeInTheDocument()
    expect(within(navigation).queryByRole('link', { name: 'Configuración' })).not.toBeInTheDocument()
    expect(within(navigation).getByRole('link', { name: 'Caja' })).toBeInTheDocument()
  })

  it('uses a bottom bar with «Más» on a phone', async () => {
    mockMatchMedia(false)
    renderPrivateLayout('manager')

    const navigation = screen.getByRole('navigation', { name: 'Navegación principal' })
    expect(within(navigation).getAllByRole('link').map((link) => link.textContent)).toEqual([
      'Inicio',
      'Reservas',
      'Habitaciones',
      'Caja',
    ])
    await userEvent.click(within(navigation).getByRole('button', { name: 'Más' }))
    expect(screen.getByRole('menuitem', { name: 'Reportes' })).toBeInTheDocument()
    expect(screen.getByRole('menuitem', { name: 'Disponibilidad' })).toBeInTheDocument()
  })

  it('hides the location selector for a single location and shows it for several', () => {
    renderPrivateLayout('manager', { ...DEFAULT_SHELL_DATA, locations: [{ id: 1, name: 'Torre Norte' }] })
    expect(screen.queryByRole('combobox', { name: 'Locación' })).not.toBeInTheDocument()
  })

  it('shows the location selector when the hotel has several locations', () => {
    renderPrivateLayout('manager', {
      ...DEFAULT_SHELL_DATA,
      locations: [
        { id: 1, name: 'Torre Norte' },
        { id: 2, name: 'Torre Sur' },
      ],
      selectedLocationId: 1,
    })

    expect(screen.getByRole('combobox', { name: 'Locación' })).toBeInTheDocument()
  })

  it('shows «Abrir turno» and the empty notifications panel', async () => {
    renderPrivateLayout('receptionist')

    expect(await screen.findByRole('button', { name: 'Abrir turno' })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Notificaciones' }))
    expect(screen.getByRole('dialog', { name: 'Notificaciones' })).toHaveTextContent('Sin notificaciones')
  })

  it('counts what is unread in the bell, and its panel opens the notices', async () => {
    mockApi((path) => (path.startsWith('/notificaciones?') ? notificationPage() : null))
    renderPrivateLayout('manager')

    await userEvent.click(await screen.findByRole('button', { name: 'Notificaciones, 3 sin leer' }))

    const panel = screen.getByRole('dialog', { name: 'Notificaciones' })
    expect(within(panel).getByRole('link', { name: /Falla reportada/ })).toHaveAttribute(
      'href',
      '/mantenimiento/4',
    )
    expect(within(panel).getByRole('link', { name: 'Ver todas' })).toHaveAttribute(
      'href',
      '/notificaciones',
    )
  })

  it('counts what is unread in the «Notificaciones» tab of housekeeping, which has no bell', async () => {
    mockMatchMedia(false)
    mockApi((path) => (path.startsWith('/notificaciones?') ? notificationPage() : null))
    renderPrivateLayout('housekeeping')

    expect(
      await screen.findByRole('link', { name: /^Notificaciones\s*, 3 sin leer$/ }),
    ).toHaveAttribute('href', '/notificaciones')
    expect(screen.getByRole('link', { name: 'Mis tareas' })).toBeInTheDocument()
  })

  it('logs out from the user menu through the session module', async () => {
    vi.restoreAllMocks() // the real client again, so the logout reaches the stubbed `fetch`
    const fetchMock = vi.fn().mockResolvedValue(new Response(null, { status: 204 }))
    vi.stubGlobal('fetch', fetchMock)
    renderPrivateLayout('manager')

    await userEvent.click(screen.getByRole('button', { name: 'Menú de usuario, Ana López' }))
    expect(screen.getByText('Gerente')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('menuitem', { name: 'Cerrar sesión' }))

    expect(fetchMock).toHaveBeenCalledWith('/api/auth/logout', expect.objectContaining({ method: 'POST' }))
    expect(hotelSessionStore.getSession()).toBeNull()
  })

  it.each(['manager', 'receptionist', 'housekeeping'] as const)(
    'links «Mi cuenta» from the user menu of %s, before «Cerrar sesión»',
    async (role) => {
      renderPrivateLayout(role)

      await userEvent.click(screen.getByRole('button', { name: 'Menú de usuario, Ana López' }))

      const items = screen.getAllByRole('menuitem')
      expect(items.map((item) => item.textContent)).toEqual(['Mi cuenta', 'Cerrar sesión'])
      expect(screen.getByRole('menuitem', { name: 'Mi cuenta' })).toHaveAttribute('href', '/mi-cuenta')
    },
  )

  it('gives housekeeping its own layout: location name and four tabs, no staff menu', () => {
    mockMatchMedia(false)
    renderPrivateLayout('housekeeping', { ...DEFAULT_SHELL_DATA, assignedLocationName: 'Torre Norte' })

    const navigation = screen.getByRole('navigation', { name: 'Navegación principal' })
    expect(within(navigation).getAllByRole('link').map((link) => link.textContent)).toEqual([
      'Mis tareas',
      'Pendientes',
      'Reportar falla',
      'Notificaciones',
    ])
    expect(screen.getByText('Torre Norte')).toBeInTheDocument()
    expect(screen.queryByText('Hotel Real del Gorrión')).not.toBeInTheDocument()
  })
})
