import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, expect, it, vi } from 'vitest'

import { errorBody, jsonResponse, stubApi } from '../password/password-test-helpers'
import { Component as ActivatePlatformAccountPage } from './ActivatePlatformAccountPage'
import { API } from './platform-test-helpers'

const SUMMARY = `GET ${API}/auth/password/token/abc123`

function renderPage() {
  const router = createMemoryRouter(
    [
      { path: '/admin/activar-cuenta', Component: ActivatePlatformAccountPage },
      { path: '/admin/login', element: <h1>Panel</h1> },
    ],
    { initialEntries: ['/admin/activar-cuenta?token=abc123'] },
  )
  render(<RouterProvider router={router} />)
  return router
}

afterEach(() => {
  vi.unstubAllGlobals()
})

it('defines the password of a member and sends them to the login of the panel', async () => {
  const calls = stubApi({
    [SUMMARY]: () =>
      jsonResponse(200, {
        purpose: 'account_setup',
        user_full_name: 'Rosa Prueba',
        email: 'rosa@staysync.dev',
      }),
    [`POST ${API}/auth/password/reset`]: () => jsonResponse(204),
  })
  const router = renderPage()
  const user = userEvent.setup()
  expect(
    await screen.findByRole('heading', { name: 'Bienvenido a StaySync Admin, define tu contraseña' }),
  ).toBeInTheDocument()
  await user.type(screen.getByLabelText(/^Nueva contraseña/), 'NuevaClave2026')
  await user.type(screen.getByLabelText(/^Confirma tu contraseña/), 'NuevaClave2026')
  await user.click(screen.getByRole('button', { name: /contraseña$/, description: '' }))

  expect(await screen.findByRole('heading', { name: 'Panel' })).toBeInTheDocument()
  expect(router.state.location.search).toBe('?motivo=cuenta-activada')
  expect(calls[1]?.body).toEqual({ token: 'abc123', password: 'NuevaClave2026' })
})

it('says who can send another link when this one no longer works', async () => {
  stubApi({
    [SUMMARY]: () => jsonResponse(410, errorBody('token_expired', 'El enlace venció o ya se usó')),
  })
  renderPage()

  expect(await screen.findByText(/Pide a un super admin/)).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'Ir a iniciar sesión' })).toHaveAttribute('href', '/admin/login')
})
