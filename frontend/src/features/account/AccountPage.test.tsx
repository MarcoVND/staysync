import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { ApiError } from '../../shared/api'
import { hotelClient, hotelSessionStore, type HotelUser } from '../../shared/auth'
import { ToastProvider } from '../../shared/design-system'
import { Component as AccountPage } from './AccountPage'
import { SAME_AS_CURRENT_MESSAGE } from './change-password-schema'
import { PASSWORD_CHANGED_MESSAGE } from './ChangePasswordForm'

const CURRENT = 'ClaveActual123'
const NEW_PASSWORD = 'NuevaClave2026'

function signIn(overrides: Partial<HotelUser> = {}) {
  hotelSessionStore.setSession({
    accessToken: 'token',
    user: {
      id: 1,
      full_name: 'Ana López',
      email: 'ana@hotel.mx',
      role: 'receptionist',
      location_id: null,
      location: null,
      hotel_name: 'Hotel Real del Gorrión',
      hotel_timezone: 'America/Mexico_City',
      home_module: 'dashboard',
      modules: [],
      ...overrides,
    },
  })
}

function failure(status: number, code: string, message: string, details: Record<string, unknown> | null = null) {
  return new ApiError(status, { code, message, details })
}

function renderPage() {
  return render(
    <ToastProvider>
      <AccountPage />
    </ToastProvider>,
  )
}

async function fill(current: string, next: string, confirmation = next) {
  const user = userEvent.setup()
  if (current) await user.type(screen.getByLabelText(/^Contraseña actual/), current)
  if (next) await user.type(screen.getByLabelText(/^Nueva contraseña/), next)
  if (confirmation) await user.type(screen.getByLabelText(/^Confirma tu nueva contraseña/), confirmation)
  return user
}

async function submit(user: ReturnType<typeof userEvent.setup>) {
  await user.click(screen.getByRole('button', { name: 'Cambiar contraseña' }))
}

describe('AccountPage', () => {
  beforeEach(() => {
    signIn()
  })
  afterEach(() => {
    hotelSessionStore.clear()
    vi.restoreAllMocks()
  })

  it('shows the name, email, role in Spanish and hotel of the user', () => {
    renderPage()

    expect(screen.getByRole('heading', { level: 1, name: 'Mi cuenta' })).toBeInTheDocument()
    expect(screen.getByText('Ana López')).toBeInTheDocument()
    expect(screen.getByText('ana@hotel.mx')).toBeInTheDocument()
    expect(screen.getByText('Recepcionista')).toBeInTheDocument()
    expect(screen.getByText('Hotel Real del Gorrión')).toBeInTheDocument()
  })

  it('asks for the current password and the new one twice', () => {
    renderPage()

    expect(screen.getByLabelText(/^Contraseña actual/)).toBeRequired()
    expect(screen.getByLabelText(/^Nueva contraseña/)).toBeRequired()
    expect(screen.getByLabelText(/^Confirma tu nueva contraseña/)).toBeRequired()
  })

  it('shows the same live indicator as the recovery page while typing the new password', async () => {
    renderPage()
    const user = userEvent.setup()
    const indicator = screen.getByTestId('password-strength')
    expect(indicator).toHaveTextContent('0 de 10 caracteres como mínimo.')

    await user.type(screen.getByLabelText(/^Nueva contraseña/), 'abc')
    expect(indicator).toHaveTextContent('3 de 10 caracteres como mínimo.')

    await user.type(screen.getByLabelText(/^Nueva contraseña/), 'defghijk')
    expect(indicator).toHaveTextContent('Longitud válida.')
  })

  it('shows and hides each password with its own button', async () => {
    renderPage()
    const user = userEvent.setup()
    const current = screen.getByLabelText(/^Contraseña actual/)
    const next = screen.getByLabelText(/^Nueva contraseña/)
    expect(current).toHaveAttribute('type', 'password')

    await user.click(screen.getByRole('button', { name: 'Mostrar contraseña actual' }))

    expect(current).toHaveAttribute('type', 'text')
    expect(next).toHaveAttribute('type', 'password')
    expect(screen.getByRole('button', { name: 'Ocultar contraseña actual' })).toHaveAttribute('aria-pressed', 'true')
    await user.click(screen.getByRole('button', { name: 'Mostrar confirmación' }))
    expect(screen.getByLabelText(/^Confirma tu nueva contraseña/)).toHaveAttribute('type', 'text')
  })

  it('validates required fields without calling the API', async () => {
    const request = vi.spyOn(hotelClient, 'request')
    renderPage()
    const user = userEvent.setup()

    await submit(user)

    expect(await screen.findByText('Escribe tu contraseña actual')).toBeInTheDocument()
    expect(screen.getByText('La contraseña debe tener al menos 10 caracteres')).toBeInTheDocument()
    expect(screen.getByText('Escribe la contraseña otra vez')).toBeInTheDocument()
    expect(request).not.toHaveBeenCalled()
  })

  it('rejects a new password that is too short', async () => {
    const request = vi.spyOn(hotelClient, 'request')
    renderPage()

    await submit(await fill(CURRENT, 'Corta123'))

    expect(await screen.findByText('La contraseña debe tener al menos 10 caracteres')).toBeInTheDocument()
    expect(request).not.toHaveBeenCalled()
  })

  it('rejects a confirmation that does not match', async () => {
    const request = vi.spyOn(hotelClient, 'request')
    renderPage()

    await submit(await fill(CURRENT, NEW_PASSWORD, 'OtraClave20261'))

    expect(await screen.findByText('Las contraseñas no coinciden')).toBeInTheDocument()
    expect(request).not.toHaveBeenCalled()
  })

  it('rejects a new password equal to the current one', async () => {
    const request = vi.spyOn(hotelClient, 'request')
    renderPage()

    await submit(await fill(CURRENT, CURRENT))

    expect(await screen.findByText(SAME_AS_CURRENT_MESSAGE)).toBeInTheDocument()
    expect(request).not.toHaveBeenCalled()
  })

  it('sends both passwords, shows the toast and empties the form on success', async () => {
    const request = vi.spyOn(hotelClient, 'request').mockResolvedValue(undefined as never)
    renderPage()

    await submit(await fill(CURRENT, NEW_PASSWORD))

    expect(await screen.findByText(PASSWORD_CHANGED_MESSAGE)).toBeInTheDocument()
    expect(PASSWORD_CHANGED_MESSAGE).toBe('Tu contraseña se actualizó. Cerramos tus otras sesiones.')
    expect(request).toHaveBeenCalledWith('/auth/password/change', {
      method: 'POST',
      body: { current_password: CURRENT, new_password: NEW_PASSWORD },
    })
    expect(screen.getByLabelText(/^Contraseña actual/)).toHaveValue('')
    expect(screen.getByLabelText(/^Nueva contraseña/)).toHaveValue('')
    expect(screen.getByLabelText(/^Confirma tu nueva contraseña/)).toHaveValue('')
    expect(screen.getByTestId('password-strength')).toHaveTextContent('0 de 10 caracteres')
  })

  it('shows the message of a wrong current password next to its field', async () => {
    vi.spyOn(hotelClient, 'request').mockRejectedValue(
      failure(422, 'validation_error', 'Datos inválidos', {
        current_password: ['La contraseña actual no es correcta'],
      }),
    )
    renderPage()

    await submit(await fill(CURRENT, NEW_PASSWORD))

    const field = screen.getByLabelText(/^Contraseña actual/)
    await waitFor(() => {
      expect(field).toBeInvalid()
    })
    expect(screen.getByText('La contraseña actual no es correcta')).toBeInTheDocument()
    expect(screen.queryByText(PASSWORD_CHANGED_MESSAGE)).not.toBeInTheDocument()
    // What the user typed stays, so they can fix the one field.
    expect(screen.getByLabelText(/^Nueva contraseña/)).toHaveValue(NEW_PASSWORD)
  })

  it('maps a server message about the new password to its field', async () => {
    vi.spyOn(hotelClient, 'request').mockRejectedValue(
      failure(422, 'validation_error', 'Datos inválidos', {
        new_password: ['La nueva contraseña debe ser distinta de la actual'],
      }),
    )
    renderPage()

    await submit(await fill(CURRENT, NEW_PASSWORD))

    await waitFor(() => {
      expect(screen.getByLabelText(/^Nueva contraseña/)).toBeInvalid()
    })
    expect(screen.getByText('La nueva contraseña debe ser distinta de la actual')).toBeInTheDocument()
  })

  it('shows the too many attempts message', async () => {
    vi.spyOn(hotelClient, 'request').mockRejectedValue(
      failure(429, 'too_many_attempts', 'Demasiados intentos. Intenta de nuevo en 15 minutos.', {
        retry_after_seconds: 900,
      }),
    )
    renderPage()

    await submit(await fill(CURRENT, NEW_PASSWORD))

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Demasiados intentos. Intenta de nuevo en 15 minutos.',
    )
  })

  it('shows a generic message when the server fails and keeps the form', async () => {
    vi.spyOn(hotelClient, 'request').mockRejectedValue(failure(500, 'internal_error', 'Error'))
    renderPage()

    await submit(await fill(CURRENT, NEW_PASSWORD))

    expect(await screen.findByRole('alert')).toHaveTextContent('No pudimos cambiar tu contraseña')
    expect(screen.getByLabelText(/^Contraseña actual/)).toHaveValue(CURRENT)
  })

  it('shows the housekeeping role in Spanish', () => {
    signIn({ role: 'housekeeping' })
    renderPage()

    expect(screen.getByText('Personal de limpieza')).toBeInTheDocument()
  })
})
