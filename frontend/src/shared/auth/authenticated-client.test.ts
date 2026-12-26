import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { ApiError } from '../api'
import { createAuthenticatedClient } from './authenticated-client'
import { createSessionStore, type Session } from './session-store'

type TestUser = { name: string }

const SESSION_EXPIRED = {
  code: 'session_expired',
  message: 'Tu sesión expiró',
  details: null,
}
const HOTEL_UNAVAILABLE = {
  code: 'hotel_unavailable',
  message: 'Hotel suspendido, contacta a StaySync',
  details: null,
}

function json(status: number, body: unknown) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

function sessionWith(accessToken: string): Session<TestUser> {
  return { accessToken, user: { name: 'Ana' } }
}

function setup(
  options: {
    initialToken?: string
    refresh?: () => Promise<Session<TestUser>>
  } = {},
) {
  const store = createSessionStore<TestUser>()
  if (options.initialToken) store.setSession(sessionWith(options.initialToken))
  const refresh = vi.fn(options.refresh ?? (() => Promise.resolve(sessionWith('new-token'))))
  const onSessionLost = vi.fn()
  const client = createAuthenticatedClient({ store, refresh, onSessionLost })
  return { store, refresh, onSessionLost, client }
}

function authorizationOf(call: unknown[]): string | null {
  const init = call[1] as RequestInit
  return new Headers(init.headers).get('Authorization')
}

describe('authenticated client', () => {
  let fetchMock: ReturnType<typeof vi.fn>

  beforeEach(() => {
    fetchMock = vi.fn()
    vi.stubGlobal('fetch', fetchMock)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('sends the access token as a Bearer header', async () => {
    fetchMock.mockImplementation(() => Promise.resolve(json(200, { ok: true })))
    const { client } = setup({ initialToken: 'token-1' })

    const result = await client.request<{ ok: boolean }>('/reservations')

    expect(result).toEqual({ ok: true })
    expect(fetchMock).toHaveBeenCalledWith('/api/reservations', expect.any(Object))
    expect(authorizationOf(fetchMock.mock.calls[0] ?? [])).toBe('Bearer token-1')
  })

  it('refreshes once on a 401 and repeats the request with the new token', async () => {
    fetchMock
      .mockResolvedValueOnce(json(401, SESSION_EXPIRED))
      .mockResolvedValueOnce(json(200, { ok: true }))
    const { client, refresh, store } = setup({ initialToken: 'old-token' })

    const result = await client.request<{ ok: boolean }>('/reservations', {
      method: 'POST',
      body: { a: 1 },
    })

    expect(result).toEqual({ ok: true })
    expect(refresh).toHaveBeenCalledTimes(1)
    expect(fetchMock).toHaveBeenCalledTimes(2)
    expect(authorizationOf(fetchMock.mock.calls[0] ?? [])).toBe('Bearer old-token')
    expect(authorizationOf(fetchMock.mock.calls[1] ?? [])).toBe('Bearer new-token')
    expect((fetchMock.mock.calls[1]?.[1] as RequestInit).body).toBe('{"a":1}')
    expect(store.getSession()?.accessToken).toBe('new-token')
  })

  it('downloads a private file with the token, refreshing once on a 401', async () => {
    fetchMock
      .mockResolvedValueOnce(json(401, SESSION_EXPIRED))
      .mockResolvedValueOnce(new Response('foto', { status: 200 }))
    const { client, refresh } = setup({ initialToken: 'old-token' })

    const blob = await client.download('/foto')

    expect(await blob.text()).toBe('foto')
    expect(refresh).toHaveBeenCalledTimes(1)
    expect(authorizationOf(fetchMock.mock.calls[1] ?? [])).toBe('Bearer new-token')
  })

  it('triggers a single refresh when several requests get a 401 at the same time', async () => {
    fetchMock.mockImplementation((_url: string, init: RequestInit) => {
      const token = new Headers(init.headers).get('Authorization')
      return Promise.resolve(
        token === 'Bearer new-token' ? json(200, { ok: true }) : json(401, SESSION_EXPIRED),
      )
    })
    const { client, refresh } = setup({ initialToken: 'old-token' })

    const results = await Promise.all([
      client.request('/a'),
      client.request('/b'),
      client.request('/c'),
    ])

    expect(results).toHaveLength(3)
    expect(refresh).toHaveBeenCalledTimes(1)
    // 3 first attempts + 3 retries
    expect(fetchMock).toHaveBeenCalledTimes(6)
  })

  it('does not refresh again when a late 401 arrives after another request already refreshed', async () => {
    let releaseSlowResponse: (response: Response) => void = () => undefined
    fetchMock
      .mockImplementationOnce(
        () =>
          new Promise<Response>((resolve) => {
            releaseSlowResponse = resolve
          }),
      )
      .mockResolvedValueOnce(json(401, SESSION_EXPIRED))
      .mockImplementation(() => Promise.resolve(json(200, { ok: true })))
    const { client, refresh } = setup({ initialToken: 'old-token' })

    const slow = client.request('/slow')
    await client.request('/fast') // gets the 401, refreshes, retries
    releaseSlowResponse(json(401, SESSION_EXPIRED)) // the slow one used the old token
    await slow

    expect(refresh).toHaveBeenCalledTimes(1)
  })

  it('clears the session and goes to the login when the refresh fails', async () => {
    fetchMock.mockImplementation(() => Promise.resolve(json(401, SESSION_EXPIRED)))
    const { client, store, onSessionLost } = setup({
      initialToken: 'old-token',
      refresh: () => Promise.reject(new ApiError(401, SESSION_EXPIRED)),
    })

    await expect(client.request('/reservations')).rejects.toMatchObject({
      status: 401,
    })

    expect(store.getSession()).toBeNull()
    expect(onSessionLost).toHaveBeenCalledExactlyOnceWith('sesion-expirada')
    expect(fetchMock).toHaveBeenCalledTimes(1) // the request is not repeated
  })

  it('goes to the login with the hotel reason when the refresh says the hotel is suspended', async () => {
    fetchMock.mockImplementation(() => Promise.resolve(json(401, SESSION_EXPIRED)))
    const { client, store, onSessionLost } = setup({
      initialToken: 'old-token',
      refresh: () => Promise.reject(new ApiError(403, HOTEL_UNAVAILABLE)),
    })

    await expect(client.request('/reservations')).rejects.toBeInstanceOf(ApiError)

    expect(store.getSession()).toBeNull()
    expect(onSessionLost).toHaveBeenCalledExactlyOnceWith('hotel-suspendido')
  })

  it('goes to the login at once on a 403 hotel_unavailable, without refreshing', async () => {
    fetchMock.mockImplementation(() => Promise.resolve(json(403, HOTEL_UNAVAILABLE)))
    const { client, store, refresh, onSessionLost } = setup({
      initialToken: 'token',
    })

    await expect(client.request('/reservations')).rejects.toMatchObject({
      status: 403,
      code: 'hotel_unavailable',
    })

    expect(refresh).not.toHaveBeenCalled()
    expect(store.getSession()).toBeNull()
    expect(onSessionLost).toHaveBeenCalledExactlyOnceWith('hotel-suspendido')
  })

  it('refreshes only once per request: a second 401 ends the session', async () => {
    fetchMock.mockImplementation(() => Promise.resolve(json(401, SESSION_EXPIRED)))
    const { client, refresh, store, onSessionLost } = setup({
      initialToken: 'old-token',
    })

    await expect(client.request('/reservations')).rejects.toMatchObject({
      status: 401,
    })

    expect(refresh).toHaveBeenCalledTimes(1)
    expect(fetchMock).toHaveBeenCalledTimes(2)
    expect(store.getSession()).toBeNull()
    expect(onSessionLost).toHaveBeenCalledExactlyOnceWith('sesion-expirada')
  })

  it('does not refresh for errors other than 401', async () => {
    fetchMock.mockResolvedValue(
      json(403, {
        code: 'forbidden',
        message: 'No tienes permiso para realizar esta acción',
        details: null,
      }),
    )
    const { client, refresh, onSessionLost } = setup({ initialToken: 'token' })

    await expect(client.request('/reports')).rejects.toMatchObject({
      status: 403,
    })

    expect(refresh).not.toHaveBeenCalled()
    expect(onSessionLost).not.toHaveBeenCalled()
  })

  it('lets network errors through without losing the session', async () => {
    fetchMock.mockRejectedValue(new TypeError('Failed to fetch'))
    const { client, store, onSessionLost } = setup({ initialToken: 'token' })

    await expect(client.request('/reservations')).rejects.toBeInstanceOf(TypeError)

    expect(store.getSession()).not.toBeNull()
    expect(onSessionLost).not.toHaveBeenCalled()
  })

  describe('restoreSession', () => {
    it('keeps the session in memory without calling the API', async () => {
      const { client, refresh } = setup({ initialToken: 'token' })

      expect(await client.restoreSession()).toEqual({ restored: true })
      expect(refresh).not.toHaveBeenCalled()
    })

    it('recovers the session with a refresh when the app was just opened', async () => {
      const { client, store, refresh } = setup()

      expect(await client.restoreSession()).toEqual({ restored: true })

      expect(refresh).toHaveBeenCalledTimes(1)
      expect(store.getSession()?.accessToken).toBe('new-token')
    })

    it('reports why it could not recover the session', async () => {
      const { client, store } = setup({
        refresh: () => Promise.reject(new ApiError(401, SESSION_EXPIRED)),
      })

      expect(await client.restoreSession()).toEqual({
        restored: false,
        reason: 'sesion-expirada',
      })
      expect(store.getSession()).toBeNull()
    })

    it('reports a suspended hotel', async () => {
      const { client } = setup({
        refresh: () => Promise.reject(new ApiError(403, HOTEL_UNAVAILABLE)),
      })

      expect(await client.restoreSession()).toEqual({
        restored: false,
        reason: 'hotel-suspendido',
      })
    })

    it('does not treat a network error as a lost session', async () => {
      const { client } = setup({
        refresh: () => Promise.reject(new TypeError('Failed to fetch')),
      })

      await expect(client.restoreSession()).rejects.toBeInstanceOf(TypeError)
    })
  })
})
