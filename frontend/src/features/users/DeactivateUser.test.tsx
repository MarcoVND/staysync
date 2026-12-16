import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { hotelSessionStore } from '../../shared/auth'
import { Component as UserDetailPage } from './UserDetailPage'
import { Component as UsersPage } from './UsersPage'
import { apiFailure, mockApi, signInAsManager, type RequestHandler } from '../../shared/testing/api-test-helpers'
import {
  renderWithProviders,
  userDetail,
  userPage,
  userSummary,
} from './users-test-helpers'
import type { UserSummary } from './users-api'

// The signed-in manager is user 1.
const OWN = userSummary({ id: 1, full_name: 'Ana López' })
const ACTIVE = userSummary({
  id: 2,
  full_name: 'Bea Ramírez',
  email: 'bea@hotel.mx',
  role: 'receptionist',
})
const INACTIVE = userSummary({
  id: 3,
  full_name: 'Iván Inactivo',
  email: 'ivan@hotel.mx',
  role: 'receptionist',
  is_active: false,
})
const PENDING_INACTIVE = userSummary({
  id: 4,
  full_name: 'Paola Pendiente',
  email: 'paola@hotel.mx',
  role: 'receptionist',
  is_active: false,
  pending_activation: true,
})

function rowOf(name: string): HTMLElement {
  return screen.getByRole('row', { name: new RegExp(name) })
}

/** A list API whose users change when a status action is called, like the real one. */
function statefulApi(initial: UserSummary[], onAction?: RequestHandler) {
  let users = initial
  const handler: RequestHandler = (path, init) => {
    const action = /^\/usuarios\/(\d+)\/(desactivar|reactivar)$/.exec(path)
    if (action && init?.method === 'POST') {
      if (onAction) return onAction(path, init)
      const isActive = action[2] === 'reactivar'
      users = users.map((user) =>
        user.id === Number(action[1]) ? { ...user, is_active: isActive } : user,
      )
      return userDetail(users.find((user) => user.id === Number(action[1])))
    }
    return userPage(users)
  }
  return mockApi(handler)
}

describe('deactivating and reactivating from the list', () => {
  beforeEach(() => {
    signInAsManager()
  })
  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  it('offers «Desactivar» on every account but the own one', async () => {
    statefulApi([OWN, ACTIVE])
    renderWithProviders(<UsersPage />)
    await screen.findByText('Bea Ramírez')

    expect(
      within(rowOf('Bea Ramírez')).getByRole('button', { name: 'Desactivar a Bea Ramírez' }),
    ).toBeInTheDocument()
    expect(
      within(rowOf('Ana López')).queryByRole('button', { name: /Desactivar/ }),
    ).not.toBeInTheDocument()
    expect(
      within(rowOf('Ana López')).queryByRole('button', { name: /Reactivar/ }),
    ).not.toBeInTheDocument()
  })

  it('asks for confirmation, explaining that sessions close and the history is kept', async () => {
    const api = statefulApi([OWN, ACTIVE])
    renderWithProviders(<UsersPage />)
    await screen.findByText('Bea Ramírez')

    await userEvent.click(screen.getByRole('button', { name: 'Desactivar a Bea Ramírez' }))

    const dialog = await screen.findByRole('dialog', { name: 'Desactivar usuario' })
    expect(
      within(dialog).getByText(/Se cerrarán sus sesiones abiertas de inmediato/),
    ).toBeInTheDocument()
    expect(
      within(dialog).getByText(/Se conserva su historial: reservaciones, pagos y cortes/),
    ).toBeInTheDocument()
    expect(api).not.toHaveBeenCalledWith('/usuarios/2/desactivar', expect.anything())

    await userEvent.click(within(dialog).getByRole('button', { name: 'Cancelar' }))
    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    })
    expect(api).not.toHaveBeenCalledWith('/usuarios/2/desactivar', expect.anything())
  })

  it('deactivates after confirming, shows a toast and refreshes the list with the dimmed row', async () => {
    const api = statefulApi([OWN, ACTIVE])
    renderWithProviders(<UsersPage />)
    await screen.findByText('Bea Ramírez')
    await userEvent.click(screen.getByRole('button', { name: 'Desactivar a Bea Ramírez' }))
    const dialog = await screen.findByRole('dialog', { name: 'Desactivar usuario' })

    await userEvent.click(within(dialog).getByRole('button', { name: 'Desactivar' }))

    expect(await screen.findByText('Usuario desactivado')).toBeInTheDocument()
    expect(api).toHaveBeenCalledWith('/usuarios/2/desactivar', { method: 'POST' })
    await waitFor(() => {
      expect(within(rowOf('Bea Ramírez')).getByText('Inactivo')).toBeInTheDocument()
    })
    expect(rowOf('Bea Ramírez').className).toMatch(/inactiveRow/)
    expect(
      within(rowOf('Bea Ramírez')).getByRole('button', { name: 'Reactivar a Bea Ramírez' }),
    ).toBeInTheDocument()
  })

  it('shows an error toast and keeps the user active when deactivating fails', async () => {
    statefulApi([OWN, ACTIVE], () => {
      throw apiFailure(500, 'internal_error', 'Error')
    })
    renderWithProviders(<UsersPage />)
    await screen.findByText('Bea Ramírez')
    await userEvent.click(screen.getByRole('button', { name: 'Desactivar a Bea Ramírez' }))

    await userEvent.click(
      within(await screen.findByRole('dialog', { name: 'Desactivar usuario' })).getByRole(
        'button',
        {
          name: 'Desactivar',
        },
      ),
    )

    expect(await screen.findByText('No se pudo desactivar al usuario')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Cancelar' }))
    expect(await screen.findByRole('row', { name: /Bea Ramírez/ })).toBeInTheDocument()
    expect(rowOf('Bea Ramírez').className).not.toMatch(/inactiveRow/)
  })

  it('dims the inactive rows, labels them «Inactivo» and offers «Reactivar»', async () => {
    statefulApi([OWN, ACTIVE, INACTIVE, PENDING_INACTIVE])
    renderWithProviders(<UsersPage />)
    await screen.findByText('Iván Inactivo')

    expect(rowOf('Iván Inactivo').className).toMatch(/inactiveRow/)
    expect(within(rowOf('Iván Inactivo')).getByText('Inactivo')).toBeInTheDocument()
    expect(rowOf('Bea Ramírez').className).not.toMatch(/inactiveRow/)
    expect(
      within(rowOf('Iván Inactivo')).getByRole('button', { name: 'Reactivar a Iván Inactivo' }),
    ).toBeInTheDocument()
    // a deactivated user who never activated has no valid link: no resend until they are reactivated
    expect(
      within(rowOf('Paola Pendiente')).queryByRole('button', { name: /Reenviar/ }),
    ).not.toBeInTheDocument()
  })

  it('reactivates without confirmation, with a toast, and the row returns to normal', async () => {
    const api = statefulApi([OWN, INACTIVE])
    renderWithProviders(<UsersPage />)
    await screen.findByText('Iván Inactivo')

    await userEvent.click(screen.getByRole('button', { name: 'Reactivar a Iván Inactivo' }))

    expect(await screen.findByText('Usuario reactivado')).toBeInTheDocument()
    expect(api).toHaveBeenCalledWith('/usuarios/3/reactivar', { method: 'POST' })
    await waitFor(() => {
      expect(rowOf('Iván Inactivo').className).not.toMatch(/inactiveRow/)
    })
    expect(within(rowOf('Iván Inactivo')).getByText('Activo')).toBeInTheDocument()
  })
})

describe('deactivating and reactivating from the detail page', () => {
  beforeEach(() => {
    signInAsManager()
  })
  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  function renderDetail(userId: number) {
    return renderWithProviders(<UserDetailPage />, {
      path: `/config/usuarios/${userId}`,
      routePath: '/config/usuarios/:id',
    })
  }

  function detailApi(initial: UserSummary) {
    let user = userDetail(initial)
    return mockApi((path, init) => {
      if (path === '/locaciones') return []
      if (init?.method === 'POST') {
        user = { ...user, is_active: path.endsWith('reactivar') }
      }
      return user
    })
  }

  it('hides the action on the own account', async () => {
    detailApi(OWN)
    renderDetail(1)
    await screen.findByLabelText(/^Nombre completo/)

    expect(screen.queryByRole('button', { name: 'Desactivar' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Reactivar' })).not.toBeInTheDocument()
  })

  it('deactivates after the confirmation and then offers «Reactivar»', async () => {
    const api = detailApi(ACTIVE)
    renderDetail(2)
    await userEvent.click(await screen.findByRole('button', { name: 'Desactivar' }))
    const dialog = await screen.findByRole('dialog', { name: 'Desactivar usuario' })
    expect(within(dialog).getByText(/Se conserva su historial/)).toBeInTheDocument()

    await userEvent.click(within(dialog).getByRole('button', { name: 'Desactivar' }))

    expect(await screen.findByText('Usuario desactivado')).toBeInTheDocument()
    expect(api).toHaveBeenCalledWith('/usuarios/2/desactivar', { method: 'POST' })
    expect(await screen.findByRole('button', { name: 'Reactivar' })).toBeInTheDocument()
    expect(screen.getByText('Inactivo')).toBeInTheDocument()
  })

  it('reactivates an inactive user', async () => {
    const api = detailApi(INACTIVE)
    renderDetail(3)

    await userEvent.click(await screen.findByRole('button', { name: 'Reactivar' }))

    expect(await screen.findByText('Usuario reactivado')).toBeInTheDocument()
    expect(api).toHaveBeenCalledWith('/usuarios/3/reactivar', { method: 'POST' })
    expect(await screen.findByRole('button', { name: 'Desactivar' })).toBeInTheDocument()
  })
})
