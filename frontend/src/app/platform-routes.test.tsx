import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, within } from '@testing-library/react'
import { createMemoryRouter, RouterProvider, type RouteObject } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { hotelSessionStore, panelSessionStore, type PanelRole } from '../shared/auth'
import { ToastProvider } from '../shared/design-system'
import { errorBody, jsonResponse, stubApi } from '../features/password/password-test-helpers'
import { panelUser, sessionBody } from '../features/platform/platform-test-helpers'
import { signInAs } from '../shared/testing/api-test-helpers'
import { mockMatchMedia } from '../test/match-media'
import { PLATFORM_PATH_MODULES, platformMenuFor } from './platform-access'
import { routes } from './router'

const REFRESH = 'POST /plataforma/auth/refresh'

function renderAt(url: string) {
  const router = createMemoryRouter(routes, { initialEntries: [url] })
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <ToastProvider>
        <RouterProvider router={router} />
      </ToastProvider>
    </QueryClientProvider>,
  )
  return router
}

function signInPanel(role: PanelRole) {
  panelSessionStore.setSession({ accessToken: 'token', user: panelUser(role) })
}

describe('admin panel routes', () => {
  beforeEach(() => {
    mockMatchMedia(true)
  })
  afterEach(() => {
    vi.unstubAllGlobals()
    panelSessionStore.clear()
    hotelSessionStore.clear()
  })

  it('declares the access of every page', () => {
    const gate = routes
      .find(({ path }) => path === '/admin')
      ?.children?.find((route: RouteObject) => route.index !== true)
    expect(gate?.children?.map(({ path }) => path)).toEqual(Object.keys(PLATFORM_PATH_MODULES))
    for (const page of gate?.children ?? []) expect(page.handle).toHaveProperty('platformAccess')
  })

  it('shows the team and the audit log only to a super admin', () => {
    expect(platformMenuFor('super_admin').map(({ label }) => label)).toEqual([
      'Hoteles',
      'Equipo',
      'Bitácora',
      'Mi cuenta',
    ])
    expect(platformMenuFor('support').map(({ label }) => label)).toEqual(['Hoteles', 'Mi cuenta'])
  })

  it('opens the hotels from /admin with the «StaySync Admin» layout', async () => {
    signInPanel('support')
    stubApi({ 'GET /plataforma/hoteles': () => jsonResponse(200, { items: [], total: 0, page: 1, page_size: 20 }) })
    const router = renderAt('/admin')

    expect(await screen.findByRole('heading', { level: 1, name: 'Hoteles' })).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/admin/hoteles')
    expect(screen.getByText('StaySync Admin')).toBeInTheDocument()
    const menu = screen.getAllByRole('navigation')[0] as HTMLElement
    expect(within(menu).queryByRole('link', { name: 'Equipo' })).not.toBeInTheDocument()
    expect(document.documentElement.dataset.app).toBe('platform')
  })

  it.each(['/admin/equipo', '/admin/bitacora'])('denies %s to support', async (path) => {
    signInPanel('support')
    renderAt(path)
    expect(await screen.findByText(/pide a un super admin/)).toBeInTheDocument()
  })

  it('does not let a hotel session into the panel', async () => {
    signInAs('manager')
    stubApi({ [REFRESH]: () => jsonResponse(401, errorBody('invalid_session', 'Tu sesión expiró')) })
    const router = renderAt('/admin/hoteles')
    expect(
      await screen.findByRole('heading', { name: 'Iniciar sesión en el panel' }),
    ).toBeInTheDocument()
    expect(router.state.location.search).toContain('volver=%2Fadmin%2Fhoteles')
  })

  it('recovers the panel session after a reload', async () => {
    stubApi({ [REFRESH]: () => jsonResponse(200, sessionBody()) })
    renderAt('/admin/equipo')
    expect(await screen.findByRole('heading', { level: 1, name: 'Equipo' })).toBeInTheDocument()
  })
})
