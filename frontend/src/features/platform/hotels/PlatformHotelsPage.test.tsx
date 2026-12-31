import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { panelSessionStore, type PanelRole } from '../../../shared/auth'
import { renderWithProviders } from '../../../shared/testing/render-with-providers'
import { jsonResponse, stubApi } from '../../password/password-test-helpers'
import { panelUser } from '../platform-test-helpers'
import { hotel, HOTELS, page } from './hotels-test-helpers'
import { Component as PlatformHotelsPage } from './PlatformHotelsPage'

function renderPage(role: PanelRole = 'support') {
  panelSessionStore.setSession({
    accessToken: 'token',
    user: panelUser(role),
  })
  renderWithProviders(<PlatformHotelsPage />, {
    path: '/admin/hoteles',
    otherRoutes: { '/admin/hoteles/:id': <h1>Detalle</h1> },
  })
  return userEvent.setup()
}

describe('PlatformHotelsPage', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
    panelSessionStore.clear()
  })

  it('lists the hotels with their identifier, status, sign-up date and contact', async () => {
    stubApi({
      [`GET ${HOTELS}`]: () =>
        jsonResponse(
          200,
          page([
            hotel(),
            hotel({
              id: 8,
              name: 'Casa Brisa',
              slug: 'casa-brisa',
              status: 'suspended',
              contact_email: null,
              contact_phone: null,
            }),
          ]),
        ),
    })
    const user = renderPage()

    const row = (await screen.findByRole('link', { name: 'Hotel Real del Gorrión' })).closest('tr')
    expect(row).toHaveTextContent('real-del-gorrion')
    expect(row).toHaveTextContent('Activo')
    expect(row).toHaveTextContent('1 mar 2026')
    expect(row).toHaveTextContent('contacto@gorrion.mx · 55 1234 5678')
    const other = screen.getByRole('link', { name: 'Casa Brisa' }).closest('tr')
    expect(other).toHaveTextContent('Suspendido')
    expect(other).toHaveTextContent('Sin contacto')

    await user.click(screen.getByRole('link', { name: 'Casa Brisa' }))
    expect(await screen.findByRole('heading', { name: 'Detalle' })).toBeInTheDocument()
  })

  it('searches by name or identifier and filters by status, from the first page', async () => {
    const calls = stubApi({
      [`GET ${HOTELS}`]: () => jsonResponse(200, page([hotel()])),
    })
    const user = renderPage()
    await screen.findByRole('link', { name: 'Hotel Real del Gorrión' })

    await user.type(screen.getByRole('searchbox', { name: 'Buscar' }), 'gorrion')
    await user.selectOptions(screen.getByRole('combobox', { name: 'Estado' }), 'Suspendido')
    await waitFor(() => {
      expect(calls.at(-1)?.url).toBe(`${HOTELS}?page=1&page_size=20&search=gorrion&status=suspended`)
    })
  })

  it('says so when no hotel matches the search', async () => {
    stubApi({ [`GET ${HOTELS}`]: () => jsonResponse(200, page([])) })
    const user = renderPage()
    expect(await screen.findByText('Aún no hay hoteles')).toBeInTheDocument()
    await user.type(screen.getByRole('searchbox', { name: 'Buscar' }), 'nada')
    expect(await screen.findByText('Ningún hotel coincide con la búsqueda')).toBeInTheDocument()
  })

  it('offers to create a hotel only to a super admin', async () => {
    stubApi({ [`GET ${HOTELS}`]: () => jsonResponse(200, page([hotel()])) })
    renderPage('super_admin')
    expect(await screen.findByRole('link', { name: 'Nuevo hotel' })).toHaveAttribute('href', '/admin/hoteles/nuevo')
  })

  it('does not offer it to support', async () => {
    stubApi({ [`GET ${HOTELS}`]: () => jsonResponse(200, page([hotel()])) })
    renderPage()
    await screen.findByRole('link', { name: 'Hotel Real del Gorrión' })
    expect(screen.queryByRole('link', { name: 'Nuevo hotel' })).not.toBeInTheDocument()
  })
})
