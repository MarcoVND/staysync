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
    expect(screen.queryByRole('heading', { name: 'Estado del servicio' })).not.toBeInTheDocument()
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

  it('offers only the status changes valid for the current status', async () => {
    stubApi({ [DETAIL]: () => jsonResponse(200, hotelDetail({ status: 'suspended' })) })
    renderPage()
    const card = (await screen.findByRole('heading', { name: 'Estado del servicio' })).closest(
      'section',
    ) as HTMLElement
    expect(
      within(card)
        .getAllByRole('button')
        .map((button) => button.textContent),
    ).toEqual(['Reactivar', 'Cancelar hotel'])
  })

  it('offers no status change for a cancelled hotel', async () => {
    stubApi({ [DETAIL]: () => jsonResponse(200, hotelDetail({ status: 'cancelled' })) })
    renderPage()
    const card = (await screen.findByRole('heading', { name: 'Estado del servicio' })).closest(
      'section',
    ) as HTMLElement
    expect(within(card).queryAllByRole('button')).toHaveLength(0)
    expect(card).toHaveTextContent('no se puede reactivar')
  })

  it('asks the reason to suspend and shows the new status', async () => {
    let current = hotelDetail({ status: 'active' })
    const calls = stubApi({
      [DETAIL]: () => jsonResponse(200, current),
      [`POST ${HOTELS}/7/suspender`]: () => {
        current = hotelDetail({ status: 'suspended' })
        return jsonResponse(200, current)
      },
    })
    const user = renderPage()
    await user.click(await screen.findByRole('button', { name: 'Suspender' }))
    const dialog = await screen.findByRole('dialog', { name: 'Suspender el hotel' })
    await user.click(within(dialog).getByRole('button', { name: 'Suspender hotel' }))
    expect(within(dialog).getByText('Escribe el motivo del cambio')).toBeInTheDocument()
    expect(calls.filter((call) => call.method === 'POST')).toHaveLength(0)

    await user.type(within(dialog).getByRole('textbox', { name: /Motivo/ }), 'Falta de pago')
    await user.click(within(dialog).getByRole('button', { name: 'Suspender hotel' }))
    expect(await screen.findByText('Hotel suspendido')).toBeInTheDocument()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(await screen.findByRole('button', { name: 'Reactivar' })).toBeInTheDocument()
    expect(calls.find((call) => call.method === 'POST')?.body).toEqual({ reason: 'Falta de pago' })
  })

  it('cancels only after typing the identifier', async () => {
    const calls = stubApi({
      [DETAIL]: () => jsonResponse(200, hotelDetail()),
      [`POST ${HOTELS}/7/cancelar`]: () => jsonResponse(200, hotelDetail({ status: 'cancelled' })),
    })
    const user = renderPage()
    await user.click(await screen.findByRole('button', { name: 'Cancelar hotel' }))
    const dialog = await screen.findByRole('dialog', { name: 'Cancelar el hotel' })
    await user.type(within(dialog).getByRole('textbox', { name: /Motivo/ }), 'Cierre')
    await user.type(within(dialog).getByRole('textbox', { name: /Identificador/ }), 'otro')
    await user.click(within(dialog).getByRole('button', { name: 'Cancelar hotel' }))
    expect(within(dialog).getByText('Escribe «real-del-gorrion» para confirmar')).toBeInTheDocument()

    await user.clear(within(dialog).getByRole('textbox', { name: /Identificador/ }))
    await user.type(within(dialog).getByRole('textbox', { name: /Identificador/ }), 'real-del-gorrion')
    await user.click(within(dialog).getByRole('button', { name: 'Cancelar hotel' }))
    expect(await screen.findByText('Hotel cancelado')).toBeInTheDocument()
    expect(calls.find((call) => call.method === 'POST')?.body).toEqual({
      reason: 'Cierre',
      confirmation: 'real-del-gorrion',
    })
  })

  it('reports when someone else already changed the status', async () => {
    stubApi({
      [DETAIL]: () => jsonResponse(200, hotelDetail({ status: 'suspended' })),
      [`POST ${HOTELS}/7/reactivar`]: () =>
        jsonResponse(
          409,
          errorBody('invalid_hotel_transition', 'Solo se puede reactivar un hotel suspendido'),
        ),
    })
    const user = renderPage()
    await user.click(await screen.findByRole('button', { name: 'Reactivar' }))
    const dialog = await screen.findByRole('dialog', { name: 'Reactivar el hotel' })
    await user.click(within(dialog).getByRole('button', { name: 'Reactivar hotel' }))
    expect(await screen.findByText('Solo se puede reactivar un hotel suspendido')).toBeInTheDocument()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })
})
