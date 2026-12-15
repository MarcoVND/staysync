import { render, screen } from '@testing-library/react'
import { RouterProvider, createMemoryRouter } from 'react-router'
import { describe, expect, it, vi } from 'vitest'

import { LoadingScreen } from '../../features/loading/LoadingScreen'
import { Component as LoginPage } from '../../features/login/LoginPage'
import { createSessionGuard, createSignedInRedirect, loginPathFor } from './session-guard'

type RestoreResult =
  { restored: true } | { restored: false; reason: 'sesion-expirada' | 'hotel-suspendido' }

function renderApp(restoreSession: () => Promise<RestoreResult>, privateElement: React.ReactNode) {
  const router = createMemoryRouter(
    [
      { path: '/login', Component: LoginPage },
      {
        loader: createSessionGuard({ restoreSession }),
        HydrateFallback: LoadingScreen,
        children: [{ path: '/', element: privateElement }],
      },
    ],
    { initialEntries: ['/'] },
  )
  render(<RouterProvider router={router} />)
  return router
}

describe('private route guard', () => {
  it('restores the session BEFORE showing the private page, with a loading state meanwhile', async () => {
    let finishRestoring: (result: RestoreResult) => void = () => undefined
    const restoreSession = vi.fn(
      () =>
        new Promise<RestoreResult>((resolve) => {
          finishRestoring = resolve
        }),
    )
    const PrivatePage = vi.fn(() => <h1>Inicio privado</h1>)

    renderApp(restoreSession, <PrivatePage />)

    expect(await screen.findByRole('status')).toHaveTextContent('Cargando…')
    expect(screen.queryByText('Inicio privado')).not.toBeInTheDocument()
    expect(PrivatePage).not.toHaveBeenCalled()

    finishRestoring({ restored: true })

    expect(await screen.findByText('Inicio privado')).toBeInTheDocument()
    expect(restoreSession).toHaveBeenCalledTimes(1)
  })

  it('sends a visitor without a session to the login with no expired-session notice', async () => {
    const router = renderApp(
      () => Promise.resolve({ restored: false, reason: 'sesion-expirada' }),
      <h1>Inicio privado</h1>,
    )

    expect(await screen.findByRole('heading', { name: 'Iniciar sesión' })).toBeInTheDocument()
    expect(screen.queryByText('Tu sesión expiró')).not.toBeInTheDocument()
    expect(screen.queryByText('Inicio privado')).not.toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/login')
    expect(router.state.location.search).toBe('')
  })

  it('sends the user to the login with the suspended-hotel reason', async () => {
    renderApp(
      () => Promise.resolve({ restored: false, reason: 'hotel-suspendido' }),
      <h1>Inicio privado</h1>,
    )

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Hotel suspendido, contacta a StaySync',
    )
  })
})

describe('login path', () => {
  it('remembers the requested private path, except the home', () => {
    expect(loginPathFor('sesion-expirada', '/reservaciones')).toBe(
      '/login?motivo=sesion-expirada&volver=%2Freservaciones',
    )
    expect(loginPathFor('sesion-expirada', '/')).toBe('/login?motivo=sesion-expirada')
    expect(loginPathFor(undefined, '/reservaciones')).toBe('/login?volver=%2Freservaciones')
    expect(loginPathFor(undefined)).toBe('/login')
  })

  it('sends the user to the login remembering the page it asked for', async () => {
    const router = createMemoryRouter(
      [
        { path: '/login', Component: LoginPage },
        {
          loader: createSessionGuard({
            restoreSession: () => Promise.resolve({ restored: false, reason: 'sesion-expirada' }),
          }),
          children: [{ path: '/reservaciones', element: <h1>Reservaciones</h1> }],
        },
      ],
      { initialEntries: ['/reservaciones'] },
    )
    render(<RouterProvider router={router} />)

    expect(await screen.findByRole('heading', { name: 'Iniciar sesión' })).toBeInTheDocument()
    expect(router.state.location.search).toBe('?volver=%2Freservaciones')
  })
})

describe('signed-in redirect of the login', () => {
  type User = { role: string }

  function renderLogin(options: {
    session: { user: User } | null
    restoreSession?: () => Promise<RestoreResult>
    url?: string
  }) {
    let session = options.session
    const restoreSession = vi.fn(options.restoreSession ?? (() => Promise.resolve({ restored: false, reason: 'sesion-expirada' } as RestoreResult)))
    const router = createMemoryRouter(
      [
        {
          path: '/login',
          Component: LoginPage,
          loader: createSignedInRedirect<User>({
            client: {
              restoreSession: async () => {
                const result = await restoreSession()
                if (result.restored) session = { user: { role: 'receptionist' } }
                return result
              },
            },
            store: { getSession: () => session as never },
            homePathOf: (user) => (user.role === 'housekeeping' ? '/mis-tareas' : '/'),
          }),
        },
        { path: '/', element: <h1>Inicio</h1> },
        { path: '/mis-tareas', element: <h1>Mis tareas</h1> },
      ],
      { initialEntries: [options.url ?? '/login'] },
    )
    render(<RouterProvider router={router} />)
    return { router, restoreSession }
  }

  it('sends a signed-in user to the home of their role without asking the API', async () => {
    const { restoreSession } = renderLogin({ session: { user: { role: 'housekeeping' } } })

    expect(await screen.findByRole('heading', { name: 'Mis tareas' })).toBeInTheDocument()
    expect(restoreSession).not.toHaveBeenCalled()
  })

  it('recovers the session from the cookie and sends the user home', async () => {
    renderLogin({ session: null, restoreSession: () => Promise.resolve({ restored: true }) })

    expect(await screen.findByRole('heading', { name: 'Inicio' })).toBeInTheDocument()
  })

  it('shows the form when there is no session', async () => {
    renderLogin({ session: null })

    expect(await screen.findByRole('heading', { name: 'Iniciar sesión' })).toBeInTheDocument()
  })

  it('does not try to restore a session that was just lost', async () => {
    const { restoreSession } = renderLogin({ session: null, url: '/login?motivo=sesion-expirada' })

    expect(await screen.findByRole('heading', { name: 'Iniciar sesión' })).toBeInTheDocument()
    expect(restoreSession).not.toHaveBeenCalled()
  })

  it('shows the form when the API cannot be reached', async () => {
    renderLogin({ session: null, restoreSession: () => Promise.reject(new TypeError('Failed to fetch')) })

    expect(await screen.findByRole('heading', { name: 'Iniciar sesión' })).toBeInTheDocument()
  })
})
