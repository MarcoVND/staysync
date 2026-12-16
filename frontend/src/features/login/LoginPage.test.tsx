import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { hotelSessionStore, type HotelRole, type HotelUser } from '../../shared/auth'
import { Component as LoginPage } from './LoginPage'
import { postLoginPath } from './post-login-path'

function userOf(role: HotelRole): HotelUser {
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

function jsonResponse(status: number, body: unknown) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

function loginSucceeds(role: HotelRole = 'manager') {
  return vi.fn().mockResolvedValue(
    jsonResponse(200, {
      access_token: 'token-1',
      token_type: 'bearer',
      expires_in: 900,
      user: userOf(role),
    }),
  )
}

function loginFails(status: number, code: string, message: string) {
  return vi.fn().mockResolvedValue(jsonResponse(status, { code, message, details: null }))
}

function renderAt(url: string) {
  const router = createMemoryRouter(
    [
      { path: '/login', Component: LoginPage },
      { path: '/', element: <h1>Inicio</h1> },
      { path: '/mis-tareas', element: <h1>Mis tareas</h1> },
      { path: '/reservaciones', element: <h1>Reservaciones</h1> },
      { path: '/reportes', element: <h1>Reportes</h1> },
      { path: '/recuperar', element: <h1>Recuperar contraseña</h1> },
    ],
    { initialEntries: [url] },
  )
  render(<RouterProvider router={router} />)
  return router
}

async function fillAndSubmit(email = 'ana@hotel.mx', password = 'secreta123') {
  const user = userEvent.setup()
  if (email) await user.type(screen.getByLabelText(/^Correo electrónico/), email)
  if (password) await user.type(screen.getByLabelText(/^Contraseña/), password)
  await user.click(screen.getByRole('button', { name: 'Iniciar sesión' }))
}

describe('LoginPage', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
    hotelSessionStore.clear()
  })

  describe('reasons for arriving', () => {
    it.each([
      ['contrasena-actualizada', 'Tu contraseña se actualizó. Ya puedes iniciar sesión.'],
      ['cuenta-activada', 'Tu cuenta está lista. Ya puedes iniciar sesión.'],
    ])('confirms the password pages with a success message (%s)', (reason, message) => {
      renderAt(`/login?motivo=${reason}`)

      expect(screen.getByRole('status')).toHaveTextContent(message)
      expect(screen.queryByRole('alert')).not.toBeInTheDocument()
      expect(screen.getByRole('heading', { level: 1, name: 'Iniciar sesión' })).toBeInTheDocument()
    })

    it('explains that the session expired', () => {
      renderAt('/login?motivo=sesion-expirada')

      expect(screen.getByRole('alert')).toHaveTextContent('Tu sesión expiró')
    })

    it('explains that the hotel is suspended', () => {
      renderAt('/login?motivo=hotel-suspendido')

      expect(screen.getByRole('alert')).toHaveTextContent('Hotel suspendido, contacta a StaySync')
    })

    it('shows no message without a reason or with an unknown one', () => {
      renderAt('/login?motivo=otra-cosa')

      expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    })
  })

  describe('form', () => {
    it('asks only for email and password, with a forgot-password link', () => {
      renderAt('/login')

      expect(screen.getByRole('heading', { level: 1, name: 'Iniciar sesión' })).toBeInTheDocument()
      expect(screen.getAllByRole('textbox')).toHaveLength(1) // the email; the password has no role
      expect(screen.getByLabelText(/^Correo electrónico/)).toBeInTheDocument()
      expect(screen.getByLabelText(/^Contraseña/)).toHaveAttribute('type', 'password')
      expect(screen.getByRole('link', { name: '¿Olvidaste tu contraseña?' })).toHaveAttribute(
        'href',
        '/recuperar',
      )
    })

    it('shows and hides the password with an accessible button', async () => {
      const user = userEvent.setup()
      renderAt('/login')
      const password = screen.getByLabelText(/^Contraseña/)

      await user.click(screen.getByRole('button', { name: 'Mostrar contraseña' }))
      expect(password).toHaveAttribute('type', 'text')
      expect(screen.getByRole('button', { name: 'Ocultar contraseña' })).toHaveAttribute(
        'aria-pressed',
        'true',
      )

      await user.click(screen.getByRole('button', { name: 'Ocultar contraseña' }))
      expect(password).toHaveAttribute('type', 'password')
    })

    it('validates in Spanish, links each error to its field and focuses the first one', async () => {
      const fetchMock = vi.fn()
      vi.stubGlobal('fetch', fetchMock)
      renderAt('/login')

      await fillAndSubmit('', '')

      const email = screen.getByLabelText(/^Correo electrónico/)
      const password = screen.getByLabelText(/^Contraseña/)
      expect(await screen.findByText('Escribe tu correo electrónico')).toBeInTheDocument()
      expect(screen.getByText('Escribe tu contraseña')).toBeInTheDocument()
      expect(email).toHaveAttribute('aria-invalid', 'true')
      expect(email).toHaveAccessibleDescription('Escribe tu correo electrónico')
      expect(password).toHaveAccessibleDescription('Escribe tu contraseña')
      expect(email).toHaveFocus()
      expect(fetchMock).not.toHaveBeenCalled()
    })

    it('rejects an email without a valid format', async () => {
      renderAt('/login')

      await fillAndSubmit('ana@', 'secreta123')

      expect(
        await screen.findByText('Escribe un correo válido, por ejemplo nombre@hotel.mx'),
      ).toBeInTheDocument()
    })
  })

  describe('submit', () => {
    it('posts only email and password, shows a loading state and opens the session', async () => {
      let finish: (response: Response) => void = () => undefined
      const fetchMock = vi.fn(
        () =>
          new Promise<Response>((resolve) => {
            finish = resolve
          }),
      )
      vi.stubGlobal('fetch', fetchMock)
      const router = renderAt('/login')

      await fillAndSubmit(' ana@hotel.mx ', 'secreta123')

      const submit = await screen.findByRole('button', { name: 'Entrando…' })
      expect(submit).toBeDisabled()
      expect(submit).toHaveAttribute('aria-busy', 'true')
      finish(
        jsonResponse(200, {
          access_token: 'token-1',
          token_type: 'bearer',
          expires_in: 900,
          user: userOf('manager'),
        }),
      )

      expect(await screen.findByRole('heading', { name: 'Inicio' })).toBeInTheDocument()
      expect(router.state.location.pathname).toBe('/')
      const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit]
      expect(url).toBe('/api/auth/login')
      expect(init).toMatchObject({ method: 'POST', credentials: 'include' })
      expect(JSON.parse(init.body as string)).toEqual({
        email: 'ana@hotel.mx',
        password: 'secreta123',
      })
      expect(hotelSessionStore.getSession()?.accessToken).toBe('token-1')
      expect(hotelSessionStore.getSession()?.user.hotel_name).toBe('Hotel Real del Gorrión')
    })

    it('sends housekeeping to its own home', async () => {
      vi.stubGlobal('fetch', loginSucceeds('housekeeping'))
      renderAt('/login')

      await fillAndSubmit()

      expect(await screen.findByRole('heading', { name: 'Mis tareas' })).toBeInTheDocument()
    })

    it('returns to the private page that was requested when the role can open it', async () => {
      vi.stubGlobal('fetch', loginSucceeds('receptionist'))
      renderAt('/login?motivo=sesion-expirada&volver=/reservaciones')

      await fillAndSubmit()

      expect(await screen.findByRole('heading', { name: 'Reservaciones' })).toBeInTheDocument()
    })

    it('goes to the home when the role cannot open the requested page', async () => {
      vi.stubGlobal('fetch', loginSucceeds('receptionist'))
      renderAt('/login?volver=/reportes')

      await fillAndSubmit()

      expect(await screen.findByRole('heading', { name: 'Inicio' })).toBeInTheDocument()
    })

    it('shows the same generic message for a 401, without opening a session', async () => {
      vi.stubGlobal('fetch', loginFails(401, 'invalid_credentials', 'Correo o contraseña incorrectos'))
      renderAt('/login')

      await fillAndSubmit()

      expect(await screen.findByRole('alert')).toHaveTextContent('Correo o contraseña incorrectos')
      expect(hotelSessionStore.getSession()).toBeNull()
      expect(screen.getByRole('button', { name: 'Iniciar sesión' })).toBeEnabled()
    })

    it('shows the message of the API for a 429', async () => {
      const message = 'Demasiados intentos. Intenta de nuevo en 15 minutos.'
      vi.stubGlobal('fetch', loginFails(429, 'too_many_attempts', message))
      renderAt('/login')

      await fillAndSubmit()

      expect(await screen.findByRole('alert')).toHaveTextContent(message)
    })

    it('shows the suspended-hotel message for a 403 hotel_unavailable', async () => {
      vi.stubGlobal(
        'fetch',
        loginFails(403, 'hotel_unavailable', 'Hotel suspendido, contacta a StaySync'),
      )
      renderAt('/login')

      await fillAndSubmit()

      expect(await screen.findByRole('alert')).toHaveTextContent(
        'Hotel suspendido, contacta a StaySync',
      )
      expect(hotelSessionStore.getSession()).toBeNull()
    })

    it('explains a network failure and lets the user try again', async () => {
      vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))
      renderAt('/login')

      await fillAndSubmit()

      await waitFor(() => {
        expect(screen.getByRole('alert')).toHaveTextContent('No pudimos conectar con el servidor')
      })
    })

    it('opens the recovery route from the forgot-password link', async () => {
      const router = renderAt('/login')

      await userEvent.click(screen.getByRole('link', { name: '¿Olvidaste tu contraseña?' }))

      expect(router.state.location.pathname).toBe('/recuperar')
    })
  })
})

describe('postLoginPath', () => {
  it.each([
    ['manager', null, '/'],
    ['housekeeping', null, '/mis-tareas'],
    ['manager', '/reportes', '/reportes'],
    ['receptionist', '/reportes', '/'],
    ['receptionist', 'https://evil.example', '/'],
    ['receptionist', '//evil.example', '/'],
    ['housekeeping', '/reservaciones', '/mis-tareas'],
    ['manager', '/no-existe', '/'],
  ] as const)('%s asking for %s lands on %s', (role, requested, expected) => {
    expect(postLoginPath(role, requested)).toBe(expected)
  })
})
