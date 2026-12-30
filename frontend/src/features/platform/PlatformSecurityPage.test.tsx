import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { panelSessionStore, type PanelRole } from '../../shared/auth'
import { renderWithProviders } from '../../shared/testing/render-with-providers'
import { errorBody, jsonResponse, stubApi } from '../password/password-test-helpers'
import { API, panelUser, SETUP_DATA } from './platform-test-helpers'
import { Component as PlatformSecurityPage } from './PlatformSecurityPage'

function renderPage(role: PanelRole, mfaEnabled: boolean) {
  panelSessionStore.setSession({ accessToken: 'token', user: panelUser(role, mfaEnabled) })
  renderWithProviders(<PlatformSecurityPage />, { path: '/admin/cuenta/seguridad' })
  return userEvent.setup()
}

describe('PlatformSecurityPage', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
    panelSessionStore.clear()
  })

  it('recommends the second factor to support and activates it with a valid code', async () => {
    const calls = stubApi({
      [`POST ${API}/mfa/configurar`]: () => jsonResponse(200, SETUP_DATA),
      [`POST ${API}/mfa/activar`]: () => jsonResponse(200, { session: null }),
    })
    const user = renderPage('support', false)
    expect(screen.getByText(/Te recomendamos activarlo/)).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Activar segundo factor' }))
    expect(await screen.findByRole('img', { name: /Código QR/ })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Copiar clave' }))
    expect(await screen.findByText('Clave copiada')).toBeInTheDocument()
    expect(await navigator.clipboard.readText()).toBe(SETUP_DATA.secret)

    await user.type(screen.getByLabelText(/^Código de 6 dígitos/), '123456')
    await user.click(screen.getByRole('button', { name: 'Activar segundo factor' }))
    expect(await screen.findByText('Tu segundo factor está activo')).toBeInTheDocument()
    expect(calls[1]?.body).toEqual({ code: '123456' })
  })

  it('does not let a super admin turn it off', () => {
    renderPage('super_admin', true)
    expect(screen.getByText(/no se puede desactivar/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Desactivar' })).not.toBeInTheDocument()
  })

  it('asks support for the password and the code to turn it off', async () => {
    let answer = () =>
      jsonResponse(422, errorBody('validation_error', 'Revisa', { password: ['La contraseña no es correcta'] }))
    const calls = stubApi({ [`POST ${API}/mfa/desactivar`]: () => answer() })
    const user = renderPage('support', true)
    await user.click(screen.getByRole('button', { name: 'Desactivar' }))
    await user.type(await screen.findByLabelText(/^Contraseña/), 'secreta123')
    await user.type(screen.getByLabelText(/^Código de 6 dígitos/), '123456')
    await user.click(screen.getByRole('button', { name: 'Desactivar' }))
    expect(await screen.findByText('La contraseña no es correcta')).toBeInTheDocument()

    answer = () => jsonResponse(204)
    await user.click(screen.getByRole('button', { name: 'Desactivar' }))
    await waitFor(() => {
      expect(screen.getByText('Tu segundo factor no está activo')).toBeInTheDocument()
    })
    expect(calls[1]?.body).toEqual({ password: 'secreta123', code: '123456' })
  })
})
