import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { ToastProvider } from '../../shared/design-system'
import { routes } from '../../app/router'
import { Component as ComponentGalleryPage } from './ComponentGalleryPage'

describe('ComponentGalleryPage', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('renders every section without console errors', () => {
    const consoleError = vi.spyOn(console, 'error')
    const consoleWarn = vi.spyOn(console, 'warn')

    render(
      <MemoryRouter>
        <ToastProvider>
          <ComponentGalleryPage />
        </ToastProvider>
      </MemoryRouter>,
    )

    expect(screen.getByRole('heading', { level: 1, name: 'Galería de componentes' })).toBeInTheDocument()
    for (const title of ['Color', 'Colores de estado', 'Botones', 'Tabla con paginación', 'Layouts']) {
      expect(screen.getByRole('heading', { level: 2, name: title })).toBeInTheDocument()
    }
    expect(screen.getAllByText('Pendiente de anticipo').length).toBeGreaterThan(0)
    expect(screen.getAllByText('Fuera de servicio').length).toBeGreaterThan(0)
    expect(consoleError).not.toHaveBeenCalled()
    expect(consoleWarn).not.toHaveBeenCalled()
  })

  it('is registered as a route in development builds', () => {
    expect(routes.some((route) => route.path === '/dev/componentes')).toBe(import.meta.env.DEV)
  })
})
