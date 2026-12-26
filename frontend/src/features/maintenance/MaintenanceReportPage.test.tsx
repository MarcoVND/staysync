import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { hotelClient, hotelSessionStore } from '../../shared/auth'
import { apiFailure, mockApi, signInAs } from '../../shared/testing/api-test-helpers'
import { renderWithProviders } from '../../shared/testing/render-with-providers'
import type { MaintenanceReport } from './maintenance-api'
import { maintenanceReport, mockObjectUrls } from './maintenance-test-helpers'
import { Component as MaintenanceReportPage } from './MaintenanceReportPage'

function renderPage() {
  return renderWithProviders(<MaintenanceReportPage />, {
    path: '/mantenimiento/5',
    routePath: '/mantenimiento/:id',
  })
}

describe('MaintenanceReportPage', () => {
  let urls: ReturnType<typeof mockObjectUrls>

  beforeEach(() => {
    urls = mockObjectUrls()
    signInAs('manager')
  })
  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  it('takes the report «En proceso»', async () => {
    let report = maintenanceReport()
    const request = mockApi((_path, init) => {
      if (init?.method === 'PATCH') report = { ...report, status: 'in_progress' }
      return report
    })
    renderPage()
    await userEvent.click(await screen.findByRole('button', { name: 'Pasar a En proceso' }))

    expect(await screen.findByText('En proceso', { selector: '[data-status]' })).toBeInTheDocument()
    expect(request).toHaveBeenCalledWith('/mantenimiento/5', {
      method: 'PATCH',
      body: { status: 'in_progress' },
    })
    expect(screen.queryByRole('button', { name: 'Pasar a En proceso' })).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Cerrar reporte' })).toBeInTheDocument()
  })

  it('closes the report with its notes and says how the room was left', async () => {
    let report: MaintenanceReport = maintenanceReport()
    const request = mockApi((_path, init) => {
      if (init?.method === 'POST') {
        report = {
          ...report,
          status: 'closed',
          room: { ...report.room, status: 'dirty' },
          resolution_notes: 'Se cambió el empaque',
          closed_by: { id: 1, full_name: 'Ana López' },
          closed_at: '2026-03-11T17:00:00Z',
        }
      }
      return report
    })
    renderPage()
    await userEvent.click(await screen.findByRole('button', { name: 'Cerrar reporte' }))
    const dialog = within(screen.getByRole('dialog', { name: 'Cerrar reporte' }))

    await userEvent.click(dialog.getByRole('button', { name: 'Cerrar reporte' }))
    expect(await dialog.findByText('Escribe cómo se resolvió.')).toBeInTheDocument()

    await userEvent.type(dialog.getByLabelText(/Cómo se resolvió/), 'Se cambió el empaque')
    await userEvent.click(dialog.getByRole('button', { name: 'Cerrar reporte' }))

    expect(await screen.findByText('La habitación 101 está: Sucia.')).toBeInTheDocument()
    expect(request).toHaveBeenCalledWith('/mantenimiento/5/cerrar', {
      method: 'POST',
      body: { resolution_notes: 'Se cambió el empaque' },
    })
    await waitFor(() => {
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    })
    expect(await screen.findByText('Ana López')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Cerrar reporte' })).not.toBeInTheDocument()
  })

  it('explains that somebody else closed it first', async () => {
    mockApi((_path, init) => {
      if (init?.method === 'POST') {
        throw apiFailure(
          409,
          'maintenance_report_invalid_transition',
          'El reporte ya está cerrado.',
        )
      }
      return maintenanceReport()
    })
    renderPage()
    await userEvent.click(await screen.findByRole('button', { name: 'Cerrar reporte' }))
    const dialog = within(screen.getByRole('dialog'))
    await userEvent.type(dialog.getByLabelText(/Cómo se resolvió/), 'Listo')
    await userEvent.click(dialog.getByRole('button', { name: 'Cerrar reporte' }))

    expect(await screen.findByText('El reporte ya está cerrado.')).toBeInTheDocument()
  })

  it('is read only for the receptionist', async () => {
    signInAs('receptionist')
    mockApi(() => maintenanceReport())
    renderPage()

    expect(await screen.findByText('La regadera gotea')).toBeInTheDocument()
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
  })

  it('downloads the photo with the session, enlarges it and releases it', async () => {
    mockApi(() => maintenanceReport({ has_photo: true }))
    const download = vi.spyOn(hotelClient, 'download').mockResolvedValue(new Blob(['foto']))
    const { unmount } = renderPage()

    await userEvent.click(await screen.findByRole('button', { name: 'Ampliar la foto' }))

    const dialog = within(screen.getByRole('dialog', { name: 'Habitación 101' }))
    expect(dialog.getByRole('img', { name: 'Foto de la falla en la habitación 101' })).toHaveAttribute(
      'src',
      'blob:foto',
    )
    expect(download.mock.calls[0]?.[0]).toBe('/mantenimiento/reportes/5/foto')
    unmount()
    expect(urls.revoke).toHaveBeenCalledTimes(urls.create.mock.calls.length)
  })

  it('says when the photo could not be loaded, without hiding the report', async () => {
    mockApi(() => maintenanceReport({ has_photo: true }))
    vi.spyOn(hotelClient, 'download').mockRejectedValue(
      apiFailure(404, 'not_found', 'No se encontró el recurso solicitado'),
    )
    renderPage()

    expect(await screen.findByText('No pudimos cargar la foto.')).toBeInTheDocument()
    expect(screen.getByText('La regadera gotea')).toBeInTheDocument()
  })

  it('says when the report does not exist', async () => {
    mockApi(() => {
      throw apiFailure(404, 'not_found', 'No se encontró el recurso solicitado')
    })
    renderPage()

    expect(await screen.findByText('No encontramos este reporte')).toBeInTheDocument()
  })
})
