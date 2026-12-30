import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { hotelSessionStore, panelSessionStore } from '../../shared/auth'
import { errorBody, jsonResponse, stubApi } from '../password/password-test-helpers'
import { Component as PlatformLoginPage } from './PlatformLoginPage'
import { API, panelUser, sessionBody, SETUP_DATA } from './platform-test-helpers'

const LOGIN = `POST ${API}/auth/login`
const VERIFY = `POST ${API}/auth/mfa`
const SETUP = `POST ${API}/mfa/configurar`
const ACTIVATE = `POST ${API}/mfa/activar`

const mfaRequired = () =>
  jsonResponse(200, { status: 'mfa_required', mfa_token: 'temp-1', expires_in: 300 })
const setupRequired = () =>
  jsonResponse(200, { status: 'mfa_setup_required', setup_token: 'setup-1', expires_in: 900 })

function renderAt(url = '/admin/login') {
  const router = createMemoryRouter(
    [
      { path: '/admin/login', Component: PlatformLoginPage },
      { path: '/admin/hoteles', element: <h1>Hoteles</h1> },
      { path: '/admin/equipo', element: <h1>Equipo</h1> },
    ],
    { initialEntries: [url] },
  )
  render(<RouterProvider router={router} />)
}

async function signIn() {
  const user = userEvent.setup()
  await user.type(screen.getByLabelText(/^Correo electrónico/), 'rosa@staysync.dev')
  await user.type(screen.getByLabelText(/^Contraseña/), 'secreta123')
  await user.click(screen.getByRole('button', { name: 'Iniciar sesión' }))
  return user
}

describe('PlatformLoginPage', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
    panelSessionStore.clear()
    hotelSessionStore.clear()
  })

  it('opens the panel for a member without second factor, apart from the hotel session', async () => {
    const calls = stubApi({ [LOGIN]: () => jsonResponse(200, sessionBody(panelUser('support', false))) })
    renderAt()
    await signIn()

    expect(await screen.findByRole('heading', { name: 'Hoteles' })).toBeInTheDocument()
    expect(calls[0]?.body).toEqual({ email: 'rosa@staysync.dev', password: 'secreta123' })
    expect(panelSessionStore.getSession()?.accessToken).toBe('panel-token')
    expect(hotelSessionStore.getSession()).toBeNull()
  })

  it.each([
    ['super_admin', 'Equipo'],
    ['support', 'Hoteles'],
  ] as const)('returns %s to the requested page only if the role can open it', async (role, title) => {
    stubApi({ [LOGIN]: () => jsonResponse(200, sessionBody(panelUser(role))) })
    renderAt('/admin/login?volver=%2Fadmin%2Fequipo')
    await signIn()

    expect(await screen.findByRole('heading', { name: title })).toBeInTheDocument()
  })

  it('shows the generic message of the API with wrong credentials', async () => {
    const message = 'Correo o contraseña incorrectos'
    stubApi({ [LOGIN]: () => jsonResponse(401, errorBody('invalid_credentials', message)) })
    renderAt()
    await signIn()

    expect(await screen.findByRole('alert')).toHaveTextContent(message)
  })

  it('has no recovery link while that page does not exist', () => {
    renderAt()
    expect(screen.queryByRole('link', { name: /olvidaste/i })).not.toBeInTheDocument()
  })

  it('paints the panel accent only while it is on screen', async () => {
    stubApi({ [LOGIN]: () => jsonResponse(200, sessionBody()) })
    renderAt()
    expect(document.documentElement.dataset.app).toBe('platform')
    await signIn()
    await screen.findByRole('heading', { name: 'Hoteles' })
    expect(document.documentElement.dataset.app).toBeUndefined()
  })

  it('asks for the code after the password and accepts one pasted with a space', async () => {
    const calls = stubApi({ [LOGIN]: mfaRequired, [VERIFY]: () => jsonResponse(200, sessionBody()) })
    renderAt()
    const user = await signIn()
    const field = await screen.findByLabelText(/^Código de 6 dígitos/)
    expect(panelSessionStore.getSession()).toBeNull()

    await user.click(field)
    await user.paste('123 456')
    expect(field).toHaveValue('123456')
    await user.click(screen.getByRole('button', { name: 'Entrar' }))

    expect(await screen.findByRole('heading', { name: 'Hoteles' })).toBeInTheDocument()
    expect(calls[1]?.body).toEqual({ mfa_token: 'temp-1', code: '123456' })
  })

  it('keeps an incomplete code from being sent and shows a wrong one next to the field', async () => {
    const calls = stubApi({
      [LOGIN]: mfaRequired,
      [VERIFY]: () =>
        jsonResponse(422, errorBody('validation_error', 'Revisa los datos', { code: ['El código no es correcto'] })),
    })
    renderAt()
    const user = await signIn()
    const field = await screen.findByLabelText(/^Código de 6 dígitos/)
    await user.type(field, '12a3')
    await user.click(screen.getByRole('button', { name: 'Entrar' }))
    expect(await screen.findByText('Escribe los 6 dígitos del código')).toBeInTheDocument()
    expect(calls).toHaveLength(1)

    fireEvent.change(field, { target: { value: '000000' } })
    await user.click(screen.getByRole('button', { name: 'Entrar' }))
    expect(await screen.findByText('El código no es correcto')).toBeInTheDocument()
  })

  it('goes back to the password when the temporary token ran out', async () => {
    stubApi({
      [LOGIN]: mfaRequired,
      [VERIFY]: () => jsonResponse(401, errorBody('invalid_session', 'Tu sesión expiró')),
    })
    renderAt()
    const user = await signIn()
    await user.type(await screen.findByLabelText(/^Código de 6 dígitos/), '123456')
    await user.click(screen.getByRole('button', { name: 'Entrar' }))

    expect(await screen.findByRole('alert')).toHaveTextContent(/Escribe tu contraseña de nuevo/)
    expect(screen.getByLabelText(/^Contraseña/)).toHaveValue('')
  })

  it('makes a super admin without second factor set it up before entering', async () => {
    stubApi({
      [LOGIN]: setupRequired,
      [SETUP]: () => jsonResponse(200, SETUP_DATA),
      [ACTIVATE]: () => jsonResponse(200, { session: sessionBody() }),
    })
    renderAt()
    const user = await signIn()

    expect(await screen.findByRole('heading', { name: 'Activa tu segundo factor' })).toBeInTheDocument()
    expect(screen.getByRole('img', { name: /Código QR/ })).toBeInTheDocument()
    expect(panelSessionStore.getSession()).toBeNull()
    const authorizations = vi
      .mocked(fetch)
      .mock.calls.map(([, init]) => new Headers(init?.headers).get('Authorization'))
    expect(authorizations[1]).toBe('Bearer setup-1')

    await user.type(screen.getByLabelText(/^Código de 6 dígitos/), '123456')
    await user.click(screen.getByRole('button', { name: 'Activar segundo factor' }))
    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'Hoteles' })).toBeInTheDocument()
    })
  })

  it('explains that the session expired', () => {
    renderAt('/admin/login?motivo=sesion-expirada')
    expect(screen.getByRole('alert')).toHaveTextContent('Tu sesión expiró')
  })
})
