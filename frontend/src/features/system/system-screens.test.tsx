import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { ApiError } from '../../shared/api'
import { RouteErrorBoundary } from './RouteErrorBoundary'
import { OfflineScreen, UnexpectedErrorScreen } from './system-screens'

function renderBoundaryFor(thrown: () => never) {
  vi.spyOn(console, 'error').mockImplementation(() => undefined)
  const router = createMemoryRouter(
    [
      {
        path: '/',
        loader: () => {
          thrown()
        },
        Component: () => <p>Pantalla</p>,
        ErrorBoundary: RouteErrorBoundary,
      },
    ],
    { initialEntries: ['/'] },
  )
  render(<RouterProvider router={router} />)
}

describe('system screens', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('shows «Sin conexión» with a retry when the request never reached the API', async () => {
    renderBoundaryFor(() => {
      throw new TypeError('Failed to fetch')
    })

    expect(await screen.findByRole('heading', { name: 'Sin conexión' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Reintentar' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Volver al inicio' })).toBeInTheDocument()
  })

  it('shows the 403 screen when the API answers forbidden', async () => {
    renderBoundaryFor(() => {
      throw new ApiError(403, {
        code: 'forbidden',
        message: 'No tienes permiso para realizar esta acción',
        details: null,
      })
    })

    expect(await screen.findByRole('heading', { name: 'Sin permiso' })).toBeInTheDocument()
  })

  it('catches an unexpected error with retry and «Volver al inicio»', async () => {
    renderBoundaryFor(() => {
      throw new Error('boom')
    })

    expect(await screen.findByRole('heading', { name: 'Algo salió mal' })).toBeInTheDocument()
    expect(screen.queryByText('boom')).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Reintentar' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Volver al inicio' })).toHaveAttribute('href', '/')
  })

  it.each([
    ['Sin conexión', OfflineScreen],
    ['Algo salió mal', UnexpectedErrorScreen],
  ])('calls onRetry from «%s»', async (title, Screen) => {
    const onRetry = vi.fn()
    const router = createMemoryRouter([{ path: '/', element: <Screen onRetry={onRetry} /> }])
    render(<RouterProvider router={router} />)

    expect(screen.getByRole('heading', { name: title })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Reintentar' }))

    expect(onRetry).toHaveBeenCalledTimes(1)
  })
})
