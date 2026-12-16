import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { hotelSessionStore } from '../../shared/auth'
import { Component as UserDetailPage, USER_UPDATED_MESSAGE } from './UserDetailPage'
import { apiFailure, mockApi, signInAsManager, type RequestHandler } from '../../shared/testing/api-test-helpers'
import {
  renderWithProviders,
  userDetail,
} from './users-test-helpers'
import type { UserDetail } from './users-api'

const LOCATIONS = [
  { id: 7, name: 'Torre Norte' },
  { id: 8, name: 'Torre Sur' },
]

// The signed-in manager is user 1 (see `signInAsManager`); the edited users are others.
const RECEPTIONIST = userDetail({
  id: 5,
  full_name: 'Luis Pérez',
  email: 'luis@hotel.mx',
  role: 'receptionist',
})

/** The API of one user: `read` answers the GET, `onPatch` the PATCH (by default, the user as is). */
function handlerFor(
  user: UserDetail | (() => UserDetail),
  onPatch?: RequestHandler,
  userId?: number,
): RequestHandler {
  const read = typeof user === 'function' ? user : () => user
  const id = userId ?? read().id
  return (path, init) => {
    if (path === '/locaciones') return LOCATIONS
    if (path === `/usuarios/${id}` && init?.method === 'PATCH') {
      return onPatch ? onPatch(path, init) : read()
    }
    if (path === `/usuarios/${id}`) return read()
    throw new Error(`Unexpected request ${path}`)
  }
}

function renderDetail(user: UserDetail) {
  return renderWithProviders(<UserDetailPage />, {
    path: `/config/usuarios/${user.id}`,
    routePath: '/config/usuarios/:id',
  })
}

describe('UserDetailPage', () => {
  beforeEach(() => {
    signInAsManager()
  })
  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  it('shows the user form with the saved values', async () => {
    mockApi(handlerFor(RECEPTIONIST))
    renderDetail(RECEPTIONIST)

    expect(await screen.findByLabelText(/^Nombre completo/)).toHaveValue('Luis Pérez')
    expect(screen.getByLabelText(/^Correo electrónico/)).toHaveValue('luis@hotel.mx')
    expect(screen.getByLabelText(/^Rol/)).toHaveValue('receptionist')
    expect(screen.queryByLabelText(/^Locación/)).not.toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 1, name: 'Luis Pérez' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Volver a usuarios/ })).toHaveAttribute(
      'href',
      '/config/usuarios',
    )
  })

  it('shows the location of housekeeping staff selected', async () => {
    const housekeeper = userDetail({
      id: 6,
      role: 'housekeeping',
      location: { id: 8, name: 'Torre Sur' },
    })
    mockApi(handlerFor(housekeeper))
    renderDetail(housekeeper)

    const location = await screen.findByLabelText(/^Locación/)
    await waitFor(() => {
      expect(location).toBeEnabled()
    })
    expect(location).toHaveValue('8')
  })

  it('says «Sin modificaciones» when nobody has edited the user', async () => {
    mockApi(handlerFor(RECEPTIONIST))
    renderDetail(RECEPTIONIST)

    expect(await screen.findByText('Sin modificaciones')).toBeInTheDocument()
  })

  it('shows who modified the user last and when, in the hotel time zone', async () => {
    const edited = {
      ...RECEPTIONIST,
      last_modified_by: { id: 1, full_name: 'Ana López' },
      // 02:30 UTC is 20:30 the day before in Mexico City (UTC-6).
      last_modified_at: '2026-03-10T02:30:00Z',
    }
    mockApi(handlerFor(edited))
    renderDetail(edited)

    const line = await screen.findByText(/^Última modificación:/)
    expect(line).toHaveTextContent('Ana López')
    expect(line).toHaveTextContent('9')
    expect(line).toHaveTextContent('20:30')
  })

  it('warns that the sessions will be closed only while the role differs from the saved one', async () => {
    mockApi(handlerFor(RECEPTIONIST))
    renderDetail(RECEPTIONIST)
    const role = await screen.findByLabelText(/^Rol/)
    expect(screen.queryByText(/Se cerrarán sus sesiones abiertas/)).not.toBeInTheDocument()

    await userEvent.selectOptions(role, 'manager')
    expect(await screen.findByText(/Se cerrarán sus sesiones abiertas/)).toBeInTheDocument()

    await userEvent.selectOptions(role, 'receptionist')
    expect(screen.queryByText(/Se cerrarán sus sesiones abiertas/)).not.toBeInTheDocument()
  })

  it('saves the changes with PATCH, confirms with a toast and shows the new last modification', async () => {
    const saved = {
      ...RECEPTIONIST,
      full_name: 'Luis Pérez Ruiz',
      role: 'manager' as const,
      last_modified_by: { id: 1, full_name: 'Ana López' },
      last_modified_at: '2026-03-10T18:00:00Z',
    }
    let stored: UserDetail = RECEPTIONIST
    const api = mockApi(
      handlerFor(
        () => stored,
        () => {
          stored = saved
          return saved
        },
        RECEPTIONIST.id,
      ),
    )
    renderDetail(RECEPTIONIST)
    const user = userEvent.setup()
    const name = await screen.findByLabelText(/^Nombre completo/)

    await user.clear(name)
    await user.type(name, '  Luis Pérez Ruiz ')
    await user.selectOptions(screen.getByLabelText(/^Rol/), 'manager')
    await user.click(screen.getByRole('button', { name: 'Guardar cambios' }))

    expect(await screen.findByText(USER_UPDATED_MESSAGE)).toBeInTheDocument()
    expect(screen.getByText('Se cerraron sus sesiones abiertas.')).toBeInTheDocument()
    expect(api).toHaveBeenCalledWith('/usuarios/5', {
      method: 'PATCH',
      body: {
        full_name: 'Luis Pérez Ruiz',
        email: 'luis@hotel.mx',
        role: 'manager',
        location_id: null,
      },
    })
    expect(await screen.findByText(/^Última modificación: Ana López/)).toBeInTheDocument()
    expect(screen.getByLabelText(/^Nombre completo/)).toHaveValue('Luis Pérez Ruiz')
  })

  it('sends the location when the role changes to housekeeping and requires it', async () => {
    const api = mockApi(handlerFor(RECEPTIONIST))
    renderDetail(RECEPTIONIST)
    const user = userEvent.setup()
    await user.selectOptions(await screen.findByLabelText(/^Rol/), 'housekeeping')
    const location = await screen.findByLabelText(/^Locación/)
    await waitFor(() => {
      expect(location).toBeEnabled()
    })

    await user.click(screen.getByRole('button', { name: 'Guardar cambios' }))
    expect(
      await screen.findByText('Selecciona la locación del personal de limpieza'),
    ).toBeInTheDocument()
    expect(api).not.toHaveBeenCalledWith(
      '/usuarios/5',
      expect.objectContaining({ method: 'PATCH' }),
    )

    await user.selectOptions(location, '7')
    await user.click(screen.getByRole('button', { name: 'Guardar cambios' }))
    await waitFor(() => {
      expect(api).toHaveBeenCalledWith('/usuarios/5', {
        method: 'PATCH',
        body: expect.objectContaining({ role: 'housekeeping', location_id: 7 }),
      })
    })
  })

  it('applies the same validations as the creation', async () => {
    const api = mockApi(handlerFor(RECEPTIONIST))
    renderDetail(RECEPTIONIST)
    const user = userEvent.setup()
    await user.clear(await screen.findByLabelText(/^Nombre completo/))
    await user.clear(screen.getByLabelText(/^Correo electrónico/))
    await user.type(screen.getByLabelText(/^Correo electrónico/), 'no-es-un-correo')

    await user.click(screen.getByRole('button', { name: 'Guardar cambios' }))

    expect(await screen.findByText('Escribe el nombre del usuario')).toBeInTheDocument()
    expect(screen.getByText(/Escribe un correo válido/)).toBeInTheDocument()
    expect(api).not.toHaveBeenCalledWith(
      '/usuarios/5',
      expect.objectContaining({ method: 'PATCH' }),
    )
  })

  it('shows the 409 «email unavailable» message next to the email and no toast', async () => {
    const message = 'Este correo ya está en uso. Usa otro correo.'
    mockApi(
      handlerFor(RECEPTIONIST, () => {
        throw apiFailure(409, 'email_unavailable', message, { email: [message] })
      }),
    )
    renderDetail(RECEPTIONIST)
    const user = userEvent.setup()
    const email = await screen.findByLabelText(/^Correo electrónico/)
    await user.clear(email)
    await user.type(email, 'otro@hotel.mx')

    await user.click(screen.getByRole('button', { name: 'Guardar cambios' }))

    expect(await screen.findByText(message)).toBeInTheDocument()
    expect(email).toBeInvalid()
    expect(screen.queryByText(USER_UPDATED_MESSAGE)).not.toBeInTheDocument()
    expect(screen.queryByText('No se pudieron guardar los cambios')).not.toBeInTheDocument()
  })

  it('shows a toast when saving fails for another reason', async () => {
    mockApi(
      handlerFor(RECEPTIONIST, () => {
        throw apiFailure(500, 'internal_error', 'Error')
      }),
    )
    renderDetail(RECEPTIONIST)
    const user = userEvent.setup()
    await user.type(await screen.findByLabelText(/^Nombre completo/), ' Jr')

    await user.click(screen.getByRole('button', { name: 'Guardar cambios' }))

    expect(await screen.findByText('No se pudieron guardar los cambios')).toBeInTheDocument()
  })

  it('disables the role of the manager on their own account, explains why and still saves the rest', async () => {
    const own = userDetail({ id: 1, full_name: 'Ana López', role: 'manager' })
    const api = mockApi(handlerFor(own))
    renderDetail(own)
    const user = userEvent.setup()
    const role = await screen.findByLabelText(/^Rol/)

    expect(role).toBeDisabled()
    expect(screen.getByText(/No puedes cambiar tu propio rol/)).toBeInTheDocument()

    await user.type(screen.getByLabelText(/^Nombre completo/), ' Torres')
    await user.click(screen.getByRole('button', { name: 'Guardar cambios' }))
    await waitFor(() => {
      expect(api).toHaveBeenCalledWith('/usuarios/1', {
        method: 'PATCH',
        body: expect.objectContaining({ full_name: 'Ana López Torres', role: 'manager' }),
      })
    })
  })

  it('tells that a pending user will get the invitation at the new email', async () => {
    const pending = { ...RECEPTIONIST, pending_activation: true }
    mockApi(handlerFor(pending))
    renderDetail(pending)

    expect(await screen.findByText(/enviaremos la invitación al nuevo correo/)).toBeInTheDocument()
    expect(screen.getByText('Pendiente de activar')).toBeInTheDocument()
  })

  it('says the user was not found when the API answers 404', async () => {
    mockApi(() => {
      throw apiFailure(404, 'not_found', 'No se encontró el recurso solicitado', {
        resource: 'user',
      })
    })
    renderDetail(RECEPTIONIST)

    expect(await screen.findByText('No encontramos a este usuario')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Volver a usuarios/ })).toBeInTheDocument()
  })

  it('shows the error state with a retry when the request fails', async () => {
    let attempts = 0
    mockApi((path) => {
      if (path === '/locaciones') return LOCATIONS
      attempts += 1
      if (attempts === 1) throw apiFailure(403, 'forbidden', 'Sin permiso')
      return RECEPTIONIST
    })
    renderDetail(RECEPTIONIST)

    await userEvent.click(await screen.findByRole('button', { name: 'Reintentar' }))

    expect(await screen.findByLabelText(/^Nombre completo/)).toHaveValue('Luis Pérez')
  })
})
