import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { PageState } from './PageState'

describe('PageState', () => {
  it('renders the content when nothing special happens', () => {
    render(<PageState>Contenido</PageState>)

    expect(screen.getByText('Contenido')).toBeInTheDocument()
  })

  it('announces the loading state instead of the content', () => {
    render(<PageState isLoading>Contenido</PageState>)

    expect(screen.getByRole('status')).toHaveTextContent('Cargando…')
    expect(screen.getByRole('status')).toHaveAttribute('aria-busy', 'true')
    expect(screen.queryByText('Contenido')).not.toBeInTheDocument()
  })

  it('shows the error with a retry button', async () => {
    const onRetry = vi.fn()
    render(
      <PageState isError errorMessage="Sin conexión con el servidor" onRetry={onRetry}>
        Contenido
      </PageState>,
    )

    expect(screen.getByRole('alert')).toHaveTextContent('No se pudo cargar la información')
    expect(screen.getByRole('alert')).toHaveTextContent('Sin conexión con el servidor')
    await userEvent.click(screen.getByRole('button', { name: 'Reintentar' }))
    expect(onRetry).toHaveBeenCalledOnce()
  })

  it('omits the retry button when there is nothing to retry', () => {
    render(<PageState isError>Contenido</PageState>)

    expect(screen.queryByRole('button', { name: 'Reintentar' })).not.toBeInTheDocument()
  })

  it('shows the empty state with its own copy', () => {
    render(
      <PageState isEmpty empty={{ title: 'Sin habitaciones', description: 'Crea la primera.' }}>
        Contenido
      </PageState>,
    )

    expect(screen.getByRole('heading', { name: 'Sin habitaciones' })).toBeInTheDocument()
    expect(screen.getByText('Crea la primera.')).toBeInTheDocument()
  })

  it('prefers loading over error and error over empty', () => {
    const { rerender } = render(
      <PageState isLoading isError isEmpty>
        Contenido
      </PageState>,
    )
    expect(screen.getByRole('status')).toBeInTheDocument()

    rerender(
      <PageState isError isEmpty>
        Contenido
      </PageState>,
    )
    expect(screen.getByRole('alert')).toBeInTheDocument()
  })
})
