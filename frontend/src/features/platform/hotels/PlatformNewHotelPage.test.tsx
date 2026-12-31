import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { panelSessionStore } from '../../../shared/auth'
import { renderWithProviders } from '../../../shared/testing/render-with-providers'
import { errorBody, jsonResponse, stubApi } from '../../password/password-test-helpers'
import { panelUser } from '../platform-test-helpers'
import { hotelDetail, HOTELS } from './hotels-test-helpers'
import { suggestSlug } from './new-hotel-schema'
import { Component as PlatformNewHotelPage } from './PlatformNewHotelPage'

function renderPage() {
  panelSessionStore.setSession({ accessToken: 'token', user: panelUser('super_admin') })
  renderWithProviders(<PlatformNewHotelPage />, {
    path: '/admin/hoteles/nuevo',
    otherRoutes: { '/admin/hoteles/:id': <h1>Detalle del hotel</h1> },
  })
  return userEvent.setup()
}

async function fillForm(user: ReturnType<typeof userEvent.setup>) {
  await user.type(screen.getByRole('textbox', { name: 'Nombre' }), 'Hotel Sol de Pátzcuaro')
  await user.type(screen.getByLabelText(/^Nombre completo/), 'Elena Ríos')
  await user.type(screen.getByLabelText(/^Correo electrónico/), 'elena@sol.mx')
}

describe('suggestSlug', () => {
  it('turns a name into a valid identifier', () => {
    expect(suggestSlug('Hotel Sol de Pátzcuaro')).toBe('hotel-sol-de-patzcuaro')
    expect(suggestSlug('  ¡Casa   Ñandú! 2 ')).toBe('casa-nandu-2')
    expect(suggestSlug('a'.repeat(70))).toHaveLength(60)
  })
})

describe('PlatformNewHotelPage', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
    panelSessionStore.clear()
  })

  it('suggests the identifier from the name and checks its format while typing', async () => {
    stubApi({})
    const user = renderPage()
    const slug = screen.getByLabelText(/^Identificador/)

    await user.type(screen.getByRole('textbox', { name: 'Nombre' }), 'Casa Brisa')
    expect(slug).toHaveValue('casa-brisa')

    await user.type(slug, ' Azul')
    expect(await screen.findByText(/Usa solo minúsculas, números y guiones/)).toBeInTheDocument()
    await user.clear(slug)
    await user.type(slug, 'casa-azul')
    expect(screen.queryByText(/Usa solo minúsculas, números y guiones/)).not.toBeInTheDocument()

    // Once typed by hand, the identifier no longer follows the name.
    await user.type(screen.getByRole('textbox', { name: 'Nombre' }), ' Hotel')
    expect(slug).toHaveValue('casa-azul')
  })

  it('shows a summary with the default policies and creates everything together', async () => {
    const calls = stubApi({ [`POST ${HOTELS}`]: () => jsonResponse(201, hotelDetail({ id: 12 })) })
    const user = renderPage()
    await fillForm(user)
    await user.click(screen.getByRole('button', { name: 'Revisar el alta' }))

    const dialog = await screen.findByRole('dialog', { name: 'Revisa el alta' })
    expect(dialog).toHaveTextContent('hotel-sol-de-patzcuaro')
    expect(dialog).toHaveTextContent('50 % del total')
    expect(dialog).toHaveTextContent('15:00')
    expect(dialog).toHaveTextContent('Persona adicional, Salida tardía, Mascota, Daños')
    expect(calls).toHaveLength(0)

    await user.click(within(dialog).getByRole('button', { name: 'Crear hotel' }))
    expect(await screen.findByRole('heading', { name: 'Detalle del hotel' })).toBeInTheDocument()
    expect(screen.getByText('Invitación enviada a elena@sol.mx')).toBeInTheDocument()
    expect(calls[0]?.body).toEqual({
      name: 'Hotel Sol de Pátzcuaro',
      slug: 'hotel-sol-de-patzcuaro',
      timezone: 'America/Mexico_City',
      status: 'trial',
      contact_email: null,
      contact_phone: null,
      manager_full_name: 'Elena Ríos',
      manager_email: 'elena@sol.mx',
    })
  })

  it('puts a taken email next to the manager field and keeps the form', async () => {
    stubApi({
      [`POST ${HOTELS}`]: () =>
        jsonResponse(
          409,
          errorBody('email_unavailable', 'Este correo ya está en uso en StaySync. Usa otro correo.', {
            manager_email: ['Este correo ya está en uso en StaySync. Usa otro correo.'],
          }),
        ),
    })
    const user = renderPage()
    await fillForm(user)
    await user.click(screen.getByRole('button', { name: 'Revisar el alta' }))
    await user.click(await screen.findByRole('button', { name: 'Crear hotel' }))

    expect(await screen.findByText('Este correo ya está en uso en StaySync. Usa otro correo.')).toBeInTheDocument()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(screen.getByLabelText(/^Correo electrónico/)).toHaveValue('elena@sol.mx')
  })
})
