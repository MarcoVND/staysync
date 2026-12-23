import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider, type RouteObject } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { canAny, hotelSessionStore, type HotelRole, type HotelUser } from '../shared/auth'
import { ToastProvider } from '../shared/design-system'
import { mockApi } from '../shared/testing/api-test-helpers'
import { mockMatchMedia } from '../test/match-media'
import { DEFAULT_SHELL_DATA, ShellDataContext } from './layouts/shell-data'
import { ACCOUNT_PATH, PATH_MODULES, ROLE_ONLY_PATHS, type RouteAccess } from './route-access'
import { routes } from './router'

vi.mock('../shared/auth/hotel-session', async (importOriginal) => {
  const original = await importOriginal<typeof import('../shared/auth/hotel-session')>()
  // The session is already open in these tests: the guard must not call the API.
  return { ...original, requireHotelSession: () => null }
})

function user(role: HotelRole): HotelUser {
  return {
    id: 1,
    full_name: 'Ana López',
    email: 'ana@hotel.mx',
    role,
    location_id: null,
    location: null,
    hotel_name: 'Hotel Real del Gorrión',
    hotel_timezone: 'America/Mexico_City',
    home_module: 'dashboard',
    modules: [],
  }
}

function privateChildren(): RouteObject[] {
  const privateRoute = routes.find((route) => route.path === undefined && route.loader !== undefined)
  const gate = privateRoute?.children?.[0]
  return gate?.children ?? []
}

function renderAt(role: HotelRole, url: string) {
  hotelSessionStore.setSession({ accessToken: 'token', user: user(role) })
  // Real routes of the app, but without the API guard.
  const router = createMemoryRouter(
    routes.map((route) => (route.loader ? { ...route, loader: undefined } : route)),
    { initialEntries: [url] },
  )
  render(
    <ShellDataContext value={DEFAULT_SHELL_DATA}>
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <ToastProvider>
        <RouterProvider router={router} />
      </ToastProvider>
      </QueryClientProvider>
    </ShellDataContext>,
  )
  return router
}

describe('private routes', () => {
  beforeEach(() => {
    mockMatchMedia(true)
    mockApi(() => null) // no open cash shift
  })
  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  it('declares the modules of every private page', () => {
    const pages = privateChildren()
    expect(pages.map((page) => page.path).sort()).toEqual(
      [...Object.keys(PATH_MODULES), ACCOUNT_PATH].sort(),
    )
    for (const page of pages) {
      const access = (page.handle as { access: RouteAccess }).access
      if (page.path === ACCOUNT_PATH) {
        expect(access).toEqual({ anyRole: true })
      } else {
        const path = page.path as keyof typeof PATH_MODULES
        expect(access, page.path).toEqual({ modules: PATH_MODULES[path], roles: ROLE_ONLY_PATHS[path] })
      }
    }
  })

  it.each([
    ['receptionist', '/reportes'],
    ['receptionist', '/configuracion'],
    ['receptionist', '/config/usuarios'],
    ['receptionist', '/config/locaciones'],
    ['receptionist', '/config/tipos'],
    ['receptionist', '/config/habitaciones'],
    ['receptionist', '/config/temporadas'],
    ['housekeeping', '/config/temporadas'],
    ['receptionist', '/config/politicas'],
    ['housekeeping', '/config/politicas'],
    ['receptionist', '/config/cargos-extra'],
    ['housekeeping', '/config/cargos-extra'],
    ['housekeeping', '/config/habitaciones'],
    ['housekeeping', '/config/tipos'],
    ['housekeeping', '/config/locaciones'],
    ['housekeeping', '/config/usuarios'],
    ['housekeeping', '/reportes'],
    ['housekeeping', '/caja'],
    ['housekeeping', '/caja/cortes'],
    ['housekeeping', '/reservaciones'],
    ['housekeeping', '/limpieza'],
  ] as const)('shows the 403 screen when %s types %s', async (role, url) => {
    const router = renderAt(role, url)

    expect(await screen.findByRole('heading', { name: 'Sin permiso' })).toBeInTheDocument()
    expect(screen.getByText('403')).toBeInTheDocument()
    expect(router.state.location.pathname).toBe(url) // no redirect
    // The layout stays, with its navigation.
    expect(screen.getByRole('navigation', { name: 'Navegación principal' })).toBeInTheDocument()
  })

  it.each(['manager', 'receptionist', 'housekeeping'] as const)(
    'opens the room board for %s (the cleaning staff through the room catalog)',
    async (role) => {
      mockApi((path) => (path.startsWith('/habitaciones/estado') ? [] : null))

      renderAt(role, '/habitaciones')

      expect(await screen.findByRole('heading', { name: 'Habitaciones' })).toBeInTheDocument()
      expect(screen.queryByText('403')).not.toBeInTheDocument()
    },
  )

  it.each(['manager', 'receptionist'] as const)(
    'opens the cleaning screen for %s',
    async (role) => {
      mockApi((path) => (path.startsWith('/limpieza/tareas') ? [] : null))

      renderAt(role, '/limpieza')

      expect(await screen.findByRole('heading', { name: 'Limpieza' })).toBeInTheDocument()
      expect(await screen.findByRole('region', { name: /Pendientes/ })).toBeInTheDocument()
      expect(screen.queryByText('403')).not.toBeInTheDocument()
    },
  )

  it('opens a permitted page', async () => {
    renderAt('manager', '/reportes')

    expect(await screen.findByRole('heading', { name: 'Reportes' })).toBeInTheDocument()
    expect(screen.queryByText('403')).not.toBeInTheDocument()
  })

  it.each(['manager', 'receptionist', 'housekeeping'] as const)(
    'opens «Mi cuenta» for %s, with no 403',
    async (role) => {
      const router = renderAt(role, ACCOUNT_PATH)

      expect(await screen.findByRole('heading', { name: 'Mi cuenta' })).toBeInTheDocument()
      expect(screen.queryByText('403')).not.toBeInTheDocument()
      expect(router.state.location.pathname).toBe(ACCOUNT_PATH)
    },
  )

  it('lets the 403 screen go back to the home of the role', async () => {
    const router = renderAt('receptionist', '/reportes')

    await userEvent.click(await screen.findByRole('link', { name: 'Volver al inicio' }))

    await waitFor(() => {
      expect(router.state.location.pathname).toBe('/')
    })
  })

  it.each([
    ['manager', '/mis-tareas'],
    ['manager', '/pendientes'],
    ['manager', '/mis-tareas/7'],
    ['receptionist', '/mis-tareas'],
    ['receptionist', '/pendientes'],
    ['receptionist', '/mis-tareas/7'],
  ] as const)('shows %s the 403 screen on %s, without calling the API', async (role, path) => {
    const api = mockApi(() => [])

    renderAt(role, path)

    expect(await screen.findByText('403')).toBeInTheDocument()
    expect(api.mock.calls.filter(([url]) => url.startsWith('/limpieza'))).toHaveLength(0)
  })

  it('opens the pending and my tasks screens for housekeeping, with a menu entry each', async () => {
    mockApi(() => [])
    renderAt('housekeeping', '/pendientes')

    expect(await screen.findByRole('heading', { name: 'Pendientes' })).toBeInTheDocument()
    expect(
      await screen.findByText('No hay habitaciones pendientes en tu locación'),
    ).toBeInTheDocument()
    expect(screen.queryByText('403')).not.toBeInTheDocument()
    expect(screen.getAllByRole('link', { name: /Mis tareas/ }).length).toBeGreaterThan(0)
  })

  it('opens the detail of a task for housekeeping and asks the API for it', async () => {
    const api = mockApi((path) =>
      path === '/limpieza/mis-tareas/7'
        ? {
            id: 7,
            status: 'assigned',
            room: { id: 1, code: '101', location_id: 10, location_name: 'Centro' },
            created_at: '2026-03-10T16:50:00Z',
            assignee: { id: 1, full_name: 'Ana López' },
            assigned_by: null,
            assigned_at: '2026-03-10T17:00:00Z',
            started_at: null,
            finished_at: null,
          }
        : [],
    )
    renderAt('housekeeping', '/mis-tareas/7')

    expect(await screen.findByRole('heading', { name: 'Habitación 101' })).toBeInTheDocument()
    expect(screen.queryByText('403')).not.toBeInTheDocument()
    expect(api).toHaveBeenCalledWith('/limpieza/mis-tareas/7')
  })

  it('sends housekeeping from / to /mis-tareas', async () => {
    mockApi(() => [])
    const router = renderAt('housekeeping', '/')

    expect(await screen.findByRole('heading', { name: 'Mis tareas' })).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/mis-tareas')
  })

  it.each(['manager', 'receptionist', 'housekeeping'] as const)(
    'never shows %s a menu link that leads to a 403',
    async (role) => {
      renderAt(role, role === 'housekeeping' ? '/mis-tareas' : '/')
      await screen.findByRole('heading', { level: 1 })
      const links = screen.getAllByRole('link').map((link) => link.getAttribute('href'))
      const privatePaths = links.filter((href): href is string => href !== null && href in PATH_MODULES)
      expect(privatePaths.length).toBeGreaterThan(0)

      for (const path of privatePaths) {
        const modules = PATH_MODULES[path as keyof typeof PATH_MODULES]
        expect(canAny(role, modules), `${role} ${path}`).toBe(true)
      }
    },
  )

  it('shows the not found screen for an unknown address', async () => {
    renderAt('manager', '/no-existe')

    expect(await screen.findByRole('heading', { name: 'Página no encontrada' })).toBeInTheDocument()
    expect(screen.getByText('404')).toBeInTheDocument()
    expect(within(screen.getByRole('main')).getByRole('link', { name: 'Volver al inicio' })).toHaveAttribute('href', '/')
  })
})
