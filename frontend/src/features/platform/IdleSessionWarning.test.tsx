import { act, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { panelClient, panelSessionStore, setPanelLoginNavigator } from '../../shared/auth'
import { errorBody, jsonResponse, stubApi } from '../password/password-test-helpers'
import { IdleSessionWarning } from './IdleSessionWarning'
import { API, panelUser, sessionBody } from './platform-test-helpers'

const REFRESH = `POST ${API}/auth/refresh`
const PING = `GET ${API}/auth/me`
const MINUTE = 60_000
const goToLogin = vi.fn()

async function advance(ms: number) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms)
  })
}

async function openPanel(refresh = () => jsonResponse(200, sessionBody())) {
  const calls = stubApi({ [REFRESH]: refresh, [PING]: () => jsonResponse(200, panelUser()) })
  panelSessionStore.setSession({ accessToken: 'token', user: panelUser() })
  await panelClient.request(`${API}/auth/me`)
  render(<IdleSessionWarning />)
  return () => calls.filter(({ url }) => url.endsWith('/refresh')).length
}

describe('IdleSessionWarning', () => {
  beforeEach(() => {
    vi.useFakeTimers()
    setPanelLoginNavigator(goToLogin)
  })
  afterEach(() => {
    vi.useRealTimers()
    vi.unstubAllGlobals()
    goToLogin.mockReset()
    panelSessionStore.clear()
    window.localStorage.clear()
  })

  it('warns one minute before the session closes, not earlier', async () => {
    await openPanel()
    await advance(29 * MINUTE - 2000)
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    await advance(3000)
    expect(screen.getByRole('dialog', { name: 'Tu sesión está por cerrarse' })).toBeInTheDocument()
    expect(screen.getByRole('timer')).toHaveTextContent('Quedan 59 segundos')
  })

  it('renews the session when the person stays', async () => {
    const refreshes = await openPanel()
    await advance(29 * MINUTE + 1000)
    fireEvent.click(screen.getByRole('button', { name: 'Seguir conectado' }))
    await advance(MINUTE)
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(refreshes()).toBe(1)
    expect(goToLogin).not.toHaveBeenCalled()
  })

  it('ends the session at the deadline without renewing it', async () => {
    const refreshes = await openPanel()
    await advance(30 * MINUTE + 1000)
    expect(refreshes()).toBe(0)
    expect(panelSessionStore.getSession()).toBeNull()
    expect(goToLogin).toHaveBeenCalledExactlyOnceWith('/admin/login?motivo=sesion-expirada')
  })

  it('counts the requests of this tab and of the others', async () => {
    await openPanel()
    await advance(20 * MINUTE)
    window.localStorage.setItem('staysync.panel.last-contact', String(Date.now()))
    await advance(20 * MINUTE)
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    await panelClient.request(`${API}/auth/me`)
    await advance(20 * MINUTE)
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('goes to the login if the API already closed the session, but waits without connection', async () => {
    let answer = (): Response => {
      throw new TypeError('Failed to fetch')
    }
    await openPanel(() => answer())
    await advance(29 * MINUTE + 1000)
    fireEvent.click(screen.getByRole('button', { name: 'Seguir conectado' }))
    await advance(1000)
    expect(screen.getByRole('dialog')).toBeInTheDocument()

    answer = () => jsonResponse(401, errorBody('invalid_session', 'Tu sesión expiró'))
    fireEvent.click(screen.getByRole('button', { name: 'Seguir conectado' }))
    await advance(1000)
    expect(goToLogin).toHaveBeenCalledOnce()
  })
})
