import { render, screen } from '@testing-library/react'
import { RouterProvider, createMemoryRouter } from 'react-router'
import { describe, expect, it, vi } from 'vitest'

import { LoadingScreen } from '../../features/loading/LoadingScreen'
import { Component as LoginPage } from '../../features/login/LoginPage'
import { createSessionGuard } from './session-guard'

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

  it('sends the user to the login with the expired-session reason when it cannot restore', async () => {
    const router = renderApp(
      () => Promise.resolve({ restored: false, reason: 'sesion-expirada' }),
      <h1>Inicio privado</h1>,
    )

    expect(await screen.findByRole('alert')).toHaveTextContent('Tu sesión expiró')
    expect(screen.queryByText('Inicio privado')).not.toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/login')
    expect(router.state.location.search).toBe('?motivo=sesion-expirada')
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
