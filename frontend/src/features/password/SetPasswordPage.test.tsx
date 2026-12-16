import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'

import {
  errorBody,
  jsonResponse,
  RESET_SUMMARY,
  SETUP_SUMMARY,
  stubApi,
} from './password-test-helpers'
import { Component as SetPasswordPage } from './SetPasswordPage'

const EXPIRED = errorBody('token_expired', 'El enlace venció o ya se usó')
const NEW_PASSWORD = 'NuevaClave2026'

function renderAt(url: string) {
  const router = createMemoryRouter(
    [
      { path: '/restablecer', Component: SetPasswordPage },
      { path: '/activar-cuenta', Component: SetPasswordPage },
      { path: '/recuperar', element: <h1>Recupera tu contraseña</h1> },
      { path: '/login', element: <h1>Iniciar sesión</h1> },
    ],
    { initialEntries: [url] },
  )
  render(<RouterProvider router={router} />)
  return router
}

async function fill(password: string, confirmation = password) {
  const user = userEvent.setup()
  const field = await screen.findByLabelText(/^Nueva contraseña/)
  if (password) await user.type(field, password)
  if (confirmation) await user.type(screen.getByLabelText(/^Confirma tu contraseña/), confirmation)
  return user
}

describe('SetPasswordPage', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  describe('opening the link', () => {
    it('shows a loading state while the token is validated, then the reset title', async () => {
      let answer: (response: Response) => void = () => undefined
      const calls = stubApi({
        'GET /auth/password/token/abc123': () =>
          new Promise<Response>((resolve) => {
            answer = resolve
          }),
      })
      renderAt('/restablecer?token=abc123')

      expect(screen.getByRole('status')).toHaveTextContent('Validando tu enlace')
      expect(calls[0]?.url).toBe('/auth/password/token/abc123')
      answer(jsonResponse(200, RESET_SUMMARY))

      expect(
        await screen.findByRole('heading', { level: 1, name: 'Restablece tu contraseña' }),
      ).toBeInTheDocument()
      expect(screen.getByText('Cuenta: ana@hotel.mx')).toBeInTheDocument()
    })

    it('greets the new user by hotel name in the activation page', async () => {
      stubApi({ 'GET /auth/password/token/xyz': () => jsonResponse(200, SETUP_SUMMARY) })
      renderAt('/activar-cuenta?token=xyz')

      expect(
        await screen.findByRole('heading', {
          level: 1,
          name: 'Bienvenido a Hotel Real del Gorrión, define tu contraseña',
        }),
      ).toBeInTheDocument()
    })

    it.each([
      [410, EXPIRED, 'El enlace venció o ya se usó'],
      [404, errorBody('token_invalid', 'El enlace no es válido'), 'El enlace no es válido'],
    ])('offers another link when the API answers %i', async (status, body, message) => {
      stubApi({ 'GET /auth/password/token/viejo': () => jsonResponse(status, body) })
      const router = renderAt('/restablecer?token=viejo')

      expect(await screen.findByRole('alert')).toHaveTextContent(message)
      expect(screen.queryByLabelText(/^Nueva contraseña/)).not.toBeInTheDocument()
      await userEvent.click(screen.getByRole('link', { name: 'Pedir otro enlace' }))

      expect(router.state.location.pathname).toBe('/recuperar')
    })

    it('treats a link without token as not valid, without calling the API', async () => {
      const calls = stubApi({})
      renderAt('/restablecer')

      expect(await screen.findByRole('alert')).toHaveTextContent('El enlace no es válido')
      expect(screen.getByRole('link', { name: 'Pedir otro enlace' })).toHaveAttribute('href', '/recuperar')
      expect(calls).toHaveLength(0)
    })

    it('lets the person retry when the server cannot be reached', async () => {
      let attempts = 0
      vi.stubGlobal(
        'fetch',
        vi.fn(() => {
          attempts += 1
          return attempts === 1
            ? Promise.reject(new TypeError('Failed to fetch'))
            : Promise.resolve(jsonResponse(200, RESET_SUMMARY))
        }),
      )
      renderAt('/restablecer?token=abc')

      expect(await screen.findByRole('alert')).toHaveTextContent('No pudimos conectar con el servidor')
      await userEvent.click(screen.getByRole('button', { name: 'Reintentar' }))

      expect(await screen.findByRole('heading', { name: 'Restablece tu contraseña' })).toBeInTheDocument()
    })
  })

  describe('the form', () => {
    function openForm(extra: Record<string, () => Response> = {}) {
      return stubApi({
        'GET /auth/password/token/abc': () => jsonResponse(200, RESET_SUMMARY),
        ...extra,
      })
    }

    it('shows the live length and strength with text, not only color', async () => {
      openForm()
      renderAt('/restablecer?token=abc')
      const user = await fill('')
      const indicator = screen.getByTestId('password-strength')
      expect(indicator).toHaveTextContent('0 de 10 caracteres como mínimo. Muy corta')

      await user.type(screen.getByLabelText(/^Nueva contraseña/), 'corta')
      expect(indicator).toHaveTextContent('5 de 10 caracteres como mínimo. Muy corta')

      await user.type(screen.getByLabelText(/^Nueva contraseña/), '12345')
      expect(indicator).toHaveTextContent('Longitud válida. Seguridad: Aceptable')
      expect(indicator.querySelector('[aria-live="polite"]')).not.toBeNull()
    })

    it('shows and hides both password fields', async () => {
      openForm()
      renderAt('/restablecer?token=abc')
      const user = await fill('')
      const password = screen.getByLabelText(/^Nueva contraseña/)
      const confirmation = screen.getByLabelText(/^Confirma tu contraseña/)
      expect(password).toHaveAttribute('type', 'password')
      expect(confirmation).toHaveAttribute('type', 'password')

      await user.click(screen.getByRole('button', { name: 'Mostrar contraseñas' }))

      expect(password).toHaveAttribute('type', 'text')
      expect(confirmation).toHaveAttribute('type', 'text')
      expect(screen.getByRole('button', { name: 'Ocultar contraseñas' })).toHaveAttribute('aria-pressed', 'true')
    })

    it('does not send a password shorter than 10 characters', async () => {
      const calls = openForm()
      renderAt('/restablecer?token=abc')
      const user = await fill('corta123')

      await user.click(screen.getByRole('button', { name: 'Guardar contraseña' }))

      expect(
        await screen.findByText('La contraseña debe tener al menos 10 caracteres'),
      ).toBeInTheDocument()
      expect(calls.filter((call) => call.method === 'POST')).toHaveLength(0)
    })

    it('does not send when the confirmation does not match', async () => {
      const calls = openForm()
      renderAt('/restablecer?token=abc')
      const user = await fill(NEW_PASSWORD, 'OtraClave2026')

      await user.click(screen.getByRole('button', { name: 'Guardar contraseña' }))

      expect(await screen.findByText('Las contraseñas no coinciden')).toBeInTheDocument()
      expect(calls.filter((call) => call.method === 'POST')).toHaveLength(0)
    })

    it('saves the password and goes to the login with the success reason of a reset', async () => {
      const calls = openForm({ 'POST /auth/password/reset': () => jsonResponse(204) })
      const router = renderAt('/restablecer?token=abc')
      const user = await fill(NEW_PASSWORD)

      await user.click(screen.getByRole('button', { name: 'Guardar contraseña' }))

      await waitFor(() => {
        expect(router.state.location.pathname).toBe('/login')
      })
      expect(router.state.location.search).toBe('?motivo=contrasena-actualizada')
      expect(calls.at(-1)).toEqual({
        url: '/auth/password/reset',
        method: 'POST',
        body: { token: 'abc', password: NEW_PASSWORD },
      })
    })

    it('goes to the login with the activation reason for a new account', async () => {
      stubApi({
        'GET /auth/password/token/xyz': () => jsonResponse(200, SETUP_SUMMARY),
        'POST /auth/password/reset': () => jsonResponse(204),
      })
      const router = renderAt('/activar-cuenta?token=xyz')
      const user = await fill(NEW_PASSWORD)

      await user.click(screen.getByRole('button', { name: 'Guardar contraseña' }))

      await waitFor(() => {
        expect(router.state.location.search).toBe('?motivo=cuenta-activada')
      })
    })

    it('shows the field message of a 422 from the API', async () => {
      openForm({
        'POST /auth/password/reset': () =>
          jsonResponse(
            422,
            errorBody('validation_error', 'Los datos enviados no son válidos', {
              password: ['La contraseña debe tener al menos 10 caracteres'],
            }),
          ),
      })
      renderAt('/restablecer?token=abc')
      const user = await fill(NEW_PASSWORD)

      await user.click(screen.getByRole('button', { name: 'Guardar contraseña' }))

      expect(
        await screen.findByText('La contraseña debe tener al menos 10 caracteres'),
      ).toBeInTheDocument()
    })

    it('replaces the form with the expired notice if the link stops working while typing', async () => {
      openForm({ 'POST /auth/password/reset': () => jsonResponse(410, EXPIRED) })
      renderAt('/restablecer?token=abc')
      const user = await fill(NEW_PASSWORD)

      await user.click(screen.getByRole('button', { name: 'Guardar contraseña' }))

      expect(await screen.findByRole('link', { name: 'Pedir otro enlace' })).toBeInTheDocument()
      expect(screen.queryByLabelText(/^Nueva contraseña/)).not.toBeInTheDocument()
    })

    it('keeps the form and reports a connection failure', async () => {
      let first = true
      vi.stubGlobal(
        'fetch',
        vi.fn(() => {
          if (first) {
            first = false
            return Promise.resolve(jsonResponse(200, RESET_SUMMARY))
          }
          return Promise.reject(new TypeError('Failed to fetch'))
        }),
      )
      renderAt('/restablecer?token=abc')
      const user = await fill(NEW_PASSWORD)

      await user.click(screen.getByRole('button', { name: 'Guardar contraseña' }))

      expect(await screen.findByRole('alert')).toHaveTextContent('No pudimos conectar con el servidor')
      expect(screen.getByLabelText(/^Nueva contraseña/)).toHaveValue(NEW_PASSWORD)
    })
  })
})
