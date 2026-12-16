import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { hotelSessionStore } from '../../shared/auth'
import { Component as UsersPage } from './UsersPage'
import { USER_CREATED_MESSAGE } from './NewUserPanel'
import { apiFailure, mockApi, signInAsManager, type RequestHandler } from '../../shared/testing/api-test-helpers'
import {
  renderWithProviders,
  userPage,
  userSummary,
} from './users-test-helpers'

const LOCATIONS = [
  { id: 7, name: 'Torre Norte' },
  { id: 8, name: 'Torre Sur' },
]

function handlerWith(onCreate: RequestHandler): RequestHandler {
  return (path, init) => {
    if (path === '/locaciones') return LOCATIONS
    if (path === '/usuarios' && init?.method === 'POST') return onCreate(path, init)
    return userPage([userSummary()])
  }
}

async function openPanel() {
  renderWithProviders(<UsersPage />)
  await screen.findByText('ana@hotel.mx')
  await userEvent.click(screen.getByRole('button', { name: 'Nuevo usuario' }))
  return within(await screen.findByRole('dialog', { name: 'Nuevo usuario' }))
}

type Panel = Awaited<ReturnType<typeof openPanel>>

async function fillBasics(panel: Panel, role: string, email = 'luis@hotel.mx') {
  const user = userEvent.setup()
  await user.type(panel.getByLabelText(/^Nombre completo/), '  Luis Pérez ')
  await user.type(panel.getByLabelText(/^Correo electrónico/), email)
  await user.selectOptions(panel.getByLabelText(/^Rol/), role)
  return user
}

describe('NewUserPanel', () => {
  beforeEach(() => {
    signInAsManager()
  })
  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  it('asks for name, email and role, all required, with the messages in Spanish', async () => {
    const api = mockApi(handlerWith(() => userSummary()))
    const panel = await openPanel()

    await userEvent.click(panel.getByRole('button', { name: 'Crear usuario' }))

    expect(await panel.findByText('Escribe el nombre del usuario')).toBeInTheDocument()
    expect(panel.getByText('Escribe el correo electrónico')).toBeInTheDocument()
    expect(panel.getByLabelText(/^Rol/)).toBeInvalid()
    expect(api).not.toHaveBeenCalledWith('/usuarios', expect.objectContaining({ method: 'POST' }))
  })

  it('rejects an email that is not valid', async () => {
    mockApi(handlerWith(() => userSummary()))
    const panel = await openPanel()
    const user = await fillBasics(panel, 'manager', 'esto-no-es-un-correo')

    await user.click(panel.getByRole('button', { name: 'Crear usuario' }))

    expect(await panel.findByText(/Escribe un correo válido/)).toBeInTheDocument()
  })

  it('shows the location field only for housekeeping and requires it then', async () => {
    const api = mockApi(handlerWith(() => userSummary()))
    const panel = await openPanel()
    expect(panel.queryByLabelText(/^Locación/)).not.toBeInTheDocument()

    const user = await fillBasics(panel, 'housekeeping')
    const location = await panel.findByLabelText(/^Locación/)
    await waitFor(() => {
      expect(location).toBeEnabled()
    })
    expect(panel.getByRole('option', { name: 'Torre Norte' })).toBeInTheDocument()
    await user.click(panel.getByRole('button', { name: 'Crear usuario' }))
    expect(
      await panel.findByText('Selecciona la locación del personal de limpieza'),
    ).toBeInTheDocument()
    expect(api).not.toHaveBeenCalledWith('/usuarios', expect.objectContaining({ method: 'POST' }))

    await user.selectOptions(panel.getByLabelText(/^Locación/), 'Torre Sur')
    await user.selectOptions(panel.getByLabelText(/^Rol/), 'receptionist')
    expect(panel.queryByLabelText(/^Locación/)).not.toBeInTheDocument()
  })

  it('creates the user, announces it and refreshes the list', async () => {
    let created = false
    const api = mockApi(
      handlerWith(() => {
        created = true
        return userSummary({ id: 9 })
      }),
    )
    const listCalls = () => api.mock.calls.filter(([path]) => path.startsWith('/usuarios?')).length
    const panel = await openPanel()
    const user = await fillBasics(panel, 'housekeeping')
    await waitFor(() => {
      expect(panel.getByLabelText(/^Locación/)).toBeEnabled()
    })
    await user.selectOptions(panel.getByLabelText(/^Locación/), 'Torre Sur')
    const listCallsBefore = listCalls()

    await user.click(panel.getByRole('button', { name: 'Crear usuario' }))

    expect(await screen.findByText(USER_CREATED_MESSAGE)).toBeInTheDocument()
    expect(USER_CREATED_MESSAGE).toBe('Usuario creado. Le enviamos un correo para definir su contraseña.')
    expect(created).toBe(true)
    expect(api).toHaveBeenCalledWith('/usuarios', {
      method: 'POST',
      body: {
        full_name: 'Luis Pérez',
        email: 'luis@hotel.mx',
        role: 'housekeeping',
        location_id: 8,
      },
    })
    await waitFor(() => {
      expect(listCalls()).toBeGreaterThan(listCallsBefore)
    })
    await waitFor(() => {
      expect(screen.queryByRole('dialog', { name: 'Nuevo usuario' })).not.toBeInTheDocument()
    })
  })

  it('does not send a location for the other roles', async () => {
    const api = mockApi(handlerWith(() => userSummary({ id: 9 })))
    const panel = await openPanel()
    const user = await fillBasics(panel, 'receptionist')

    await user.click(panel.getByRole('button', { name: 'Crear usuario' }))

    await waitFor(() => {
      expect(api).toHaveBeenCalledWith('/usuarios', {
        method: 'POST',
        body: { full_name: 'Luis Pérez', email: 'luis@hotel.mx', role: 'receptionist', location_id: null },
      })
    })
  })

  it('shows the 409 «email_unavailable» message next to the email field and keeps the form open', async () => {
    const message = 'Este correo ya está en uso. Usa otro correo.'
    mockApi(
      handlerWith(() => {
        throw apiFailure(409, 'email_unavailable', message, { email: [message] })
      }),
    )
    const panel = await openPanel()
    const user = await fillBasics(panel, 'manager')

    await user.click(panel.getByRole('button', { name: 'Crear usuario' }))

    const emailField = await panel.findByLabelText(/^Correo electrónico/)
    await waitFor(() => {
      expect(emailField).toHaveAccessibleDescription(message)
    })
    expect(emailField).toBeInvalid()
    expect(screen.getByRole('dialog', { name: 'Nuevo usuario' })).toBeInTheDocument()
    expect(screen.queryByText(USER_CREATED_MESSAGE)).not.toBeInTheDocument()
  })

  it('warns when the hotel has no active locations', async () => {
    mockApi((path, init) =>
      path === '/locaciones' ? [] : handlerWith(() => userSummary())(path, init),
    )
    const panel = await openPanel()

    await fillBasics(panel, 'housekeeping')

    expect(await panel.findByText(/no tiene locaciones activas/)).toBeInTheDocument()
    expect(panel.getByLabelText(/^Locación/)).toBeDisabled()
  })

  it('tells when the user could not be created for another reason', async () => {
    mockApi(
      handlerWith(() => {
        throw apiFailure(500, 'internal_error', 'Ocurrió un error inesperado')
      }),
    )
    const panel = await openPanel()
    const user = await fillBasics(panel, 'manager')

    await user.click(panel.getByRole('button', { name: 'Crear usuario' }))

    expect(await screen.findByText('No se pudo crear el usuario')).toBeInTheDocument()
  })
})
