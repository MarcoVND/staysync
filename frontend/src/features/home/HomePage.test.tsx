import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { Component as HomePage } from './HomePage'

function mockHealth(status: number, body: unknown) {
  vi.stubGlobal(
    'fetch',
    vi.fn().mockResolvedValue(
      new Response(JSON.stringify(body), {
        status,
        headers: { 'Content-Type': 'application/json' },
      }),
    ),
  )
}

function renderHomePage() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(
    <QueryClientProvider client={queryClient}>
      <HomePage />
    </QueryClientProvider>,
  )
}

describe('HomePage', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('shows the product name and the API status', async () => {
    mockHealth(200, { status: 'ok', version: '0.1.0', database: 'ok' })

    renderHomePage()

    expect(screen.getByRole('heading', { level: 1, name: 'Inicio' })).toBeInTheDocument()
    expect(await screen.findByText(/Estado de la API/)).toHaveTextContent(
      'Estado de la API: ok · Base de datos: ok · Versión 0.1.0',
    )
  })

  it('shows the degraded status when the API answers 503', async () => {
    mockHealth(503, { status: 'degraded', version: '0.1.0', database: 'error' })

    renderHomePage()

    expect(await screen.findByText(/Estado de la API/)).toHaveTextContent(
      'Estado de la API: degraded · Base de datos: error',
    )
  })

  it('shows an error when the API cannot be reached', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))

    renderHomePage()

    expect(await screen.findByRole('alert')).toHaveTextContent('No se pudo conectar con la API.')
    expect(screen.getByRole('button', { name: 'Reintentar' })).toBeInTheDocument()
  })
})
