import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { hotelSessionStore } from '../../shared/auth'
import { apiFailure, mockApi, signInAs } from '../../shared/testing/api-test-helpers'
import { renderWithProviders } from '../../shared/testing/render-with-providers'
import { maintenanceReport, mockObjectUrls } from './maintenance-test-helpers'
import { Component as ReportFailurePage } from './ReportFailurePage'

const ROOMS = [
  { id: 30, code: '101', location: { id: 10, name: 'Centro' } },
  { id: 31, code: '102', location: { id: 10, name: 'Centro' } },
]
const PHOTO = new File(['foto'], 'falla.jpg', { type: 'image/jpeg' })

function renderPage(path = '/reportar-falla') {
  return renderWithProviders(<ReportFailurePage />, {
    path,
    routePath: '/reportar-falla',
    otherRoutes: {
      '/mis-tareas': <p>Lista de mis tareas</p>,
      '/mantenimiento/:id': <p>Detalle del reporte</p>,
    },
  })
}

/** Answers the rooms and hands the report over to `onReport`. */
function mockReports(onReport: (form: FormData) => unknown = () => maintenanceReport()) {
  return mockApi((path, init) => {
    if (path.startsWith('/habitaciones')) return ROOMS
    if (path === '/mantenimiento' && init?.method === 'POST') return onReport(init.body as FormData)
    throw new Error(`Unexpected request: ${path}`)
  })
}

describe('ReportFailurePage', () => {
  let urls: ReturnType<typeof mockObjectUrls>

  beforeEach(() => {
    urls = mockObjectUrls()
    signInAs('housekeeping')
  })
  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  it('sends the room of the task, the description, the photo and the switch, and goes back to my tasks', async () => {
    const sent: FormData[] = []
    mockReports((form) => {
      sent.push(form)
      return maintenanceReport()
    })
    renderPage('/reportar-falla?habitacion=30')

    expect(await screen.findByLabelText(/Habitación/, { selector: 'select' })).toHaveValue('30')
    await userEvent.type(screen.getByLabelText(/Qué falla/), '  La regadera gotea ')
    await userEvent.upload(screen.getByTestId('photo-input'), PHOTO)
    expect(screen.getByRole('img', { name: 'Vista previa de la foto' })).toHaveAttribute(
      'src',
      'blob:foto',
    )
    expect(screen.queryByText(/pasará a Fuera de servicio/)).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('switch', { name: 'La habitación no se puede usar' }))
    expect(screen.getByText(/pasará a Fuera de servicio/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Enviar reporte' }))

    expect(await screen.findByText('Lista de mis tareas')).toBeInTheDocument()
    expect(screen.getByText('La habitación 101 quedó Fuera de servicio.')).toBeInTheDocument()
    const [form] = sent
    expect(form?.get('room_id')).toBe('30')
    expect(form?.get('description')).toBe('La regadera gotea')
    expect(form?.get('blocks_room')).toBe('true')
    expect((form?.get('photo') as File).name).toBe('falla.jpg')
    expect(urls.revoke).toHaveBeenCalledTimes(urls.create.mock.calls.length)
  })

  it('removes the photo and sends the report without it', async () => {
    const sent: FormData[] = []
    mockReports((form) => {
      sent.push(form)
      return maintenanceReport({ blocks_room: false })
    })
    renderPage('/reportar-falla?habitacion=31')
    await userEvent.type(await screen.findByLabelText(/Qué falla/), 'Foco fundido')
    await userEvent.upload(screen.getByTestId('photo-input'), PHOTO)

    await userEvent.click(screen.getByRole('button', { name: 'Quitar foto' }))

    expect(screen.queryByRole('img')).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Enviar reporte' }))
    await screen.findByText('Lista de mis tareas')
    expect(sent[0]?.has('photo')).toBe(false)
  })

  it('asks for the room and the description before sending', async () => {
    const request = mockReports()
    renderPage('/reportar-falla?habitacion=999')
    await userEvent.click(await screen.findByRole('button', { name: 'Enviar reporte' }))

    expect(await screen.findByText('Elige la habitación.')).toBeInTheDocument()
    expect(screen.getByText('Describe la falla.')).toBeInTheDocument()
    expect(request).toHaveBeenCalledTimes(1) // only the rooms
  })

  it('refuses a photo over 10 MB without sending it', async () => {
    mockReports()
    renderPage()
    const heavy = new File(['x'], 'pesada.jpg', { type: 'image/jpeg' })
    Object.defineProperty(heavy, 'size', { value: 10 * 1024 * 1024 + 1 })
    await screen.findByLabelText(/Qué falla/)

    await userEvent.upload(screen.getByTestId('photo-input'), heavy)

    expect(screen.getByRole('alert')).toHaveTextContent('La foto pesa más de 10 MB')
    expect(screen.queryByRole('img')).not.toBeInTheDocument()
  })

  it('shows the message of the API next to the photo and keeps what was written', async () => {
    mockReports(() => {
      throw apiFailure(422, 'validation_error', 'Revisa los datos', {
        photo: ['Solo se aceptan fotos JPEG, PNG o HEIC'],
      })
    })
    renderPage('/reportar-falla?habitacion=30')
    await userEvent.type(await screen.findByLabelText(/Qué falla/), 'Fuga')
    await userEvent.click(screen.getByRole('button', { name: 'Enviar reporte' }))

    expect(await screen.findByText('Solo se aceptan fotos JPEG, PNG o HEIC')).toBeInTheDocument()
    expect(screen.getByLabelText(/Qué falla/)).toHaveValue('Fuga')
  })

  it('explains a failure of the server and lets the employee try again', async () => {
    mockReports(() => {
      throw apiFailure(500, 'internal_error', 'Error')
    })
    renderPage('/reportar-falla?habitacion=30')
    await userEvent.type(await screen.findByLabelText(/Qué falla/), 'Fuga')
    await userEvent.click(screen.getByRole('button', { name: 'Enviar reporte' }))

    expect(await screen.findByText(/No se pudo enviar el reporte/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Enviar reporte' })).toBeEnabled()
  })

  it('shows the location of every room to the front desk and opens the report when it is sent', async () => {
    signInAs('receptionist')
    const request = mockReports()
    renderPage('/reportar-falla?habitacion=30')

    expect(await screen.findByRole('option', { name: '101 · Centro' })).toBeInTheDocument()
    expect(request.mock.calls[0]?.[0]).toBe('/habitaciones')
    await userEvent.type(screen.getByLabelText(/Qué falla/), 'Fuga')
    await userEvent.click(screen.getByRole('button', { name: 'Enviar reporte' }))

    expect(await screen.findByText('Detalle del reporte')).toBeInTheDocument()
  })

  it('asks only for the rooms of the location of the employee', async () => {
    const session = hotelSessionStore.getSession()
    if (!session) throw new Error('No session')
    hotelSessionStore.setSession({ ...session, user: { ...session.user, location_id: 10 } })
    const request = mockReports()
    renderPage()

    await waitFor(() => {
      expect(request.mock.calls[0]?.[0]).toBe('/habitaciones?location_id=10')
    })
    expect(await screen.findByRole('option', { name: '101' })).toBeInTheDocument()
  })

  it('shows the error and the empty states of the rooms', async () => {
    let fails = true
    mockApi(() => {
      if (fails) throw apiFailure(500, 'internal_error', 'Error')
      return []
    })
    renderPage()
    expect(await screen.findByText(/No pudimos cargar las habitaciones/)).toBeInTheDocument()

    fails = false
    await userEvent.click(screen.getByRole('button', { name: 'Reintentar' }))

    expect(await screen.findByText('No hay habitaciones')).toBeInTheDocument()
  })
})
