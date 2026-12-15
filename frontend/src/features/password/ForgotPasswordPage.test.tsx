import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { Component as ForgotPasswordPage, FORGOT_PASSWORD_MESSAGE } from './ForgotPasswordPage'
import { errorBody, jsonResponse, stubApi } from './password-test-helpers'

function renderPage() {
  const router = createMemoryRouter(
    [
      { path: '/recuperar', Component: ForgotPasswordPage },
      { path: '/login', element: <h1>Iniciar sesión</h1> },
    ],
    { initialEntries: ['/recuperar'] },
  )
  render(<RouterProvider router={router} />)
  return router
}

async function submit(email: string) {
  const user = userEvent.setup()
  await user.type(screen.getByLabelText(/^Correo electrónico/), email)
  await user.click(screen.getByRole('button', { name: 'Enviar enlace' }))
}

describe('ForgotPasswordPage', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('asks for the email and links back to the login', () => {
    renderPage()

    expect(screen.getByRole('heading', { level: 1, name: 'Recupera tu contraseña' })).toBeInTheDocument()
    expect(screen.getByLabelText(/^Correo electrónico/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Volver a iniciar sesión' })).toHaveAttribute('href', '/login')
  })

  it('validates the email before sending anything', async () => {
    const calls = stubApi({})
    renderPage()

    await userEvent.click(screen.getByRole('button', { name: 'Enviar enlace' }))
    expect(await screen.findByText('Escribe tu correo electrónico')).toBeInTheDocument()
    await userEvent.type(screen.getByLabelText(/^Correo electrónico/), 'no-es-correo')
    await userEvent.click(screen.getByRole('button', { name: 'Enviar enlace' }))

    expect(await screen.findByText(/Escribe un correo válido/)).toBeInTheDocument()
    expect(calls).toHaveLength(0)
  })

  it('sends the trimmed email and always shows the same message', async () => {
    const calls = stubApi({
      'POST /auth/password/forgot': () => jsonResponse(202, { message: FORGOT_PASSWORD_MESSAGE }),
    })
    renderPage()

    await submit(' ana@hotel.mx ')

    expect(await screen.findByRole('status')).toHaveTextContent(
      'Si el correo está registrado, te enviamos un enlace para restablecer tu contraseña.',
    )
    expect(calls).toEqual([
      { url: '/auth/password/forgot', method: 'POST', body: { email: 'ana@hotel.mx' } },
    ])
    expect(screen.queryByRole('button', { name: 'Enviar enlace' })).not.toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Volver a iniciar sesión' })).toBeInTheDocument()
  })

  it('shows the message for a registered and an unknown email alike', async () => {
    stubApi({ 'POST /auth/password/forgot': () => jsonResponse(202, {}) })
    renderPage()

    await submit('nadie@desconocido.mx')

    expect(await screen.findByRole('status')).toHaveTextContent(FORGOT_PASSWORD_MESSAGE)
  })

  it('shows the wait the API asks for when there were too many requests', async () => {
    stubApi({
      'POST /auth/password/forgot': () =>
        jsonResponse(429, errorBody('too_many_attempts', 'Demasiados intentos. Intenta de nuevo en 15 minutos.')),
    })
    renderPage()

    await submit('ana@hotel.mx')

    expect(await screen.findByRole('alert')).toHaveTextContent('Intenta de nuevo en 15 minutos')
    expect(screen.queryByRole('status')).not.toBeInTheDocument()
  })

  it('reports a connection failure and lets the person try again', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))
    renderPage()

    await submit('ana@hotel.mx')

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent('No pudimos conectar con el servidor')
    })
    expect(screen.getByRole('button', { name: 'Enviar enlace' })).toBeEnabled()
  })

  it('goes back to the login from the link', async () => {
    const router = renderPage()

    await userEvent.click(screen.getByRole('link', { name: 'Volver a iniciar sesión' }))

    expect(router.state.location.pathname).toBe('/login')
  })
})
