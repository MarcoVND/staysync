import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { hotelSessionStore } from '../../shared/auth'
import { Component as UsersPage } from './UsersPage'
import { apiFailure, mockApi, signInAsManager, type RequestHandler } from '../../shared/testing/api-test-helpers'
import {
  renderWithProviders,
  userPage,
  userSummary,
} from './users-test-helpers'

const PENDING = userSummary({
  id: 4,
  full_name: 'Luis Pendiente',
  email: 'luis@hotel.mx',
  role: 'receptionist',
  pending_activation: true,
})

function handlerWith(onResend: RequestHandler): RequestHandler {
  return (path, init) =>
    path.endsWith('/reenviar-invitacion') ? onResend(path, init) : userPage([PENDING])
}

async function clickResend() {
  const row = await screen.findByRole('row', { name: /Luis Pendiente/ })
  await userEvent.click(within(row).getByRole('button', { name: /Reenviar invitación/ }))
  return screen.findByRole('dialog', { name: 'Reenviar invitación' })
}

describe('Resend invitation', () => {
  beforeEach(() => {
    signInAsManager()
  })
  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  it('asks for confirmation before sending anything', async () => {
    const api = mockApi(handlerWith(() => undefined))
    renderWithProviders(<UsersPage />)

    const dialog = await clickResend()

    expect(within(dialog).getByText(/luis@hotel.mx/)).toBeInTheDocument()
    expect(within(dialog).getByText(/enlace anterior dejará de funcionar/)).toBeInTheDocument()
    expect(api).not.toHaveBeenCalledWith(
      '/usuarios/4/reenviar-invitacion',
      expect.anything(),
    )
    await userEvent.click(within(dialog).getByRole('button', { name: 'Cancelar' }))
    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    })
    expect(api).not.toHaveBeenCalledWith(
      '/usuarios/4/reenviar-invitacion',
      expect.anything(),
    )
  })

  it('resends after confirming and shows a toast', async () => {
    const api = mockApi(handlerWith(() => undefined))
    renderWithProviders(<UsersPage />)
    const dialog = await clickResend()

    await userEvent.click(within(dialog).getByRole('button', { name: 'Reenviar invitación' }))

    expect(await screen.findByText('Invitación reenviada')).toBeInTheDocument()
    expect(api).toHaveBeenCalledWith('/usuarios/4/reenviar-invitacion', { method: 'POST' })
    await waitFor(() => {
      expect(screen.queryByRole('dialog', { name: 'Reenviar invitación' })).not.toBeInTheDocument()
    })
  })

  it('explains it when the user already defined the password and refreshes the list', async () => {
    const api = mockApi(
      handlerWith(() => {
        throw apiFailure(409, 'user_already_active', 'Este usuario ya definió su contraseña')
      }),
    )
    renderWithProviders(<UsersPage />)
    const dialog = await clickResend()
    const listCallsBefore = api.mock.calls.filter(([path]) => path.startsWith('/usuarios?')).length

    await userEvent.click(within(dialog).getByRole('button', { name: 'Reenviar invitación' }))

    expect(await screen.findByText('Este usuario ya definió su contraseña')).toBeInTheDocument()
    await waitFor(() => {
      expect(api.mock.calls.filter(([path]) => path.startsWith('/usuarios?')).length).toBeGreaterThan(
        listCallsBefore,
      )
    })
  })

  it('tells when the invitation could not be sent', async () => {
    mockApi(
      handlerWith(() => {
        throw apiFailure(500, 'internal_error', 'Ocurrió un error inesperado')
      }),
    )
    renderWithProviders(<UsersPage />)
    const dialog = await clickResend()

    await userEvent.click(within(dialog).getByRole('button', { name: 'Reenviar invitación' }))

    expect(await screen.findByText('No se pudo reenviar la invitación')).toBeInTheDocument()
    expect(screen.getByRole('dialog', { name: 'Reenviar invitación' })).toBeInTheDocument()
  })
})
