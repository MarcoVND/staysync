import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { hotelSessionStore } from '../../shared/auth'
import { apiFailure, mockApi, signInAs } from '../../shared/testing/api-test-helpers'
import { renderWithProviders } from '../../shared/testing/render-with-providers'
import { UrlProbe } from '../../shared/testing/UrlProbe'
import type { MaintenanceReport } from './maintenance-api'
import { maintenanceReport } from './maintenance-test-helpers'
import { Component as MaintenancePage } from './MaintenancePage'

function renderPage(path = '/mantenimiento') {
  renderWithProviders(
    <>
      <MaintenancePage />
      <UrlProbe />
    </>,
    { path, routePath: '/mantenimiento' },
  )
}

function mockList(items: MaintenanceReport[], total = items.length) {
  return mockApi((path) => {
    if (path === '/locaciones') return [{ id: 10, name: 'Centro' }]
    return { items, total, page: 1, page_size: 10 }
  })
}

describe('MaintenancePage', () => {
  beforeEach(() => {
    signInAs('receptionist')
  })
  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  it('starts with the reports that are not closed and links to each one', async () => {
    const request = mockList([maintenanceReport({ has_photo: true })])
    renderPage()

    expect(await screen.findByRole('link', { name: 'Habitación 101' })).toHaveAttribute(
      'href',
      '/mantenimiento/5',
    )
    expect(screen.getByText('La regadera gotea')).toBeInTheDocument()
    expect(screen.getByText('Impide usar la habitación')).toBeInTheDocument()
    expect(screen.getByText(/Mari Limpieza.*Con foto/)).toBeInTheDocument()
    expect(request.mock.calls.map(([path]) => path)).toContain(
      '/mantenimiento?status=open&status=in_progress&page=1&page_size=10',
    )
  })

  it('filters by status and location, in the URL', async () => {
    const request = mockList([maintenanceReport()])
    renderPage('/mantenimiento?pagina=2')
    await screen.findByRole('option', { name: 'Centro' })

    await userEvent.selectOptions(screen.getByLabelText('Estado'), 'Cerrados')
    await userEvent.selectOptions(screen.getByLabelText('Locación'), 'Centro')

    expect(screen.getByTestId('url')).toHaveTextContent('/mantenimiento?estado=cerrados&locacion=10')
    await waitFor(() => {
      expect(request.mock.calls.map(([path]) => path)).toContain(
        '/mantenimiento?status=closed&location_id=10&page=1&page_size=10',
      )
    })
  })

  it('asks for every status with «Todos» and ignores an unknown one', async () => {
    const request = mockList([])
    renderPage('/mantenimiento?estado=todos')
    expect(await screen.findByText('No hay reportes que mostrar')).toBeInTheDocument()
    expect(request.mock.calls.map(([path]) => path)).toContain('/mantenimiento?page=1&page_size=10')
  })

  it('says when it could not load and tries again', async () => {
    let fails = true
    mockApi((path) => {
      if (path === '/locaciones') return []
      if (fails) throw apiFailure(500, 'internal_error', 'Error')
      return { items: [maintenanceReport()], total: 1, page: 1, page_size: 10 }
    })
    renderPage()
    expect(await screen.findByText(/No pudimos cargar los reportes/)).toBeInTheDocument()

    fails = false
    await userEvent.click(screen.getByRole('button', { name: 'Reintentar' }))

    expect(await screen.findByRole('link', { name: 'Habitación 101' })).toBeInTheDocument()
  })
})
