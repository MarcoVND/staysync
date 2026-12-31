import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { panelSessionStore, type PanelRole } from '../../../shared/auth'
import { renderWithProviders } from '../../../shared/testing/render-with-providers'
import { errorBody, jsonResponse, stubApi } from '../../password/password-test-helpers'
import { panelUser } from '../platform-test-helpers'
import { HOTEL_UPDATED_MESSAGE } from './EditHotelPanel'
import { hotelDetail, HOTELS } from './hotels-test-helpers'
import { Component as PlatformHotelDetailPage } from './PlatformHotelDetailPage'

const DETAIL = `GET ${HOTELS}/7`
const UPDATE = `PATCH ${HOTELS}/7`

function renderPage(role: PanelRole = 'super_admin', path = '/admin/hoteles/7') {
  panelSessionStore.setSession({ accessToken: 'token', user: panelUser(role) })
  renderWithProviders(<PlatformHotelDetailPage />, {
    path,
    routePath: '/admin/hoteles/:id',
  })
  return userEvent.setup()
}

describe('PlatformHotelDetailPage', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
    panelSessionStore.clear()
  })

  it('shows the hotel, its managers and its platform log', async () => {
    stubApi({ [DETAIL]: () => jsonResponse(200, hotelDetail()) })
    renderPage('support')

    expect(
      await screen.findByRole('heading', {
        level: 1,
        name: 'Hotel Real del Gorrión',
      }),
    ).toBeInTheDocument()
    expect(screen.getByText('contacto@gorrion.mx')).toBeInTheDocument()

    const managers = screen.getByRole('heading', { name: 'Gerentes' }).closest('section') as HTMLElement
    const [ana, beto] = within(managers).getAllByRole('listitem')
    expect(ana).toHaveTextContent('ana@gorrion.mx')
    expect(ana).toHaveTextContent('Activo')
    expect(ana).toHaveTextContent('Último acceso: 1 dic 2026')
    expect(beto).toHaveTextContent('Pendiente de activar')
    expect(beto).toHaveTextContent('Aún no entra')

    const history = screen.getByRole('heading', { name: 'Historial' }).closest('section') as HTMLElement
    expect(within(history).getByText('Datos del hotel editados')).toBeInTheDocument()
    expect(within(history).getByText(/Rosa Prueba/)).toBeInTheDocument()
    expect(within(history).getByText('Teléfono de contacto: vacío → 55 1234 5678')).toBeInTheDocument()

    // Support reads the hotel but cannot edit it.
    expect(screen.queryByRole('button', { name: 'Editar' })).not.toBeInTheDocument()
  })

  it('lets a super admin edit the name and contact, with the errors next to their field', async () => {
    let answer = () =>
      jsonResponse(
        422,
        errorBody('validation_error', 'Revisa', {
          contact_phone: ['El teléfono debe tener al menos 7 dígitos'],
        }),
      )
    let saved = hotelDetail()
    const calls = stubApi({
      [DETAIL]: () => jsonResponse(200, saved),
      [UPDATE]: () => answer(),
    })
    const user = renderPage()

    await user.click(await screen.findByRole('button', { name: 'Editar' }))
    const dialog = await screen.findByRole('dialog', { name: 'Editar hotel' })
    expect(dialog).toHaveTextContent('real-del-gorrion')

    const name = within(dialog).getByLabelText(/^Nombre/)
    await user.clear(name)
    await user.click(within(dialog).getByRole('button', { name: 'Guardar cambios' }))
    expect(await within(dialog).findByText('Escribe el nombre del hotel')).toBeInTheDocument()
    expect(calls).toHaveLength(1)

    await user.type(name, 'Hotel Gorrión')
    await user.clear(within(dialog).getByLabelText('Correo de contacto'))
    await user.click(within(dialog).getByRole('button', { name: 'Guardar cambios' }))
    expect(await within(dialog).findByText('El teléfono debe tener al menos 7 dígitos')).toBeInTheDocument()
    expect(calls[1]?.body).toEqual({
      name: 'Hotel Gorrión',
      contact_email: null,
      contact_phone: '55 1234 5678',
    })

    saved = hotelDetail({ name: 'Hotel Gorrión', contact_email: null })
    answer = () => jsonResponse(200, saved)
    await user.click(within(dialog).getByRole('button', { name: 'Guardar cambios' }))
    expect(await screen.findByText(HOTEL_UPDATED_MESSAGE)).toBeInTheDocument()
    expect(await screen.findByRole('heading', { level: 1, name: 'Hotel Gorrión' })).toBeInTheDocument()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('says so when the hotel does not exist', async () => {
    stubApi({
      [`GET ${HOTELS}/99`]: () => jsonResponse(404, errorBody('not_found', 'No encontrado')),
    })
    renderPage('super_admin', '/admin/hoteles/99')
    expect(await screen.findByText('No encontramos este hotel')).toBeInTheDocument()
  })
})
