import { afterEach, describe, expect, it, vi } from 'vitest'

import {
  hotelSessionStore,
  logoutHotelUser,
  requestHotelRefresh,
  setLoginNavigator,
  type HotelUser,
} from './hotel-session'

describe('requestHotelRefresh', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('posts to /auth/refresh with the cookie and returns the access token and the user', async () => {
    const user = {
      id: 1,
      full_name: 'Ana López',
      hotel_name: 'Hotel Real del Gorrión',
    }
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          access_token: 'abc',
          token_type: 'bearer',
          expires_in: 900,
          user,
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } },
      ),
    )
    vi.stubGlobal('fetch', fetchMock)

    const session = await requestHotelRefresh()

    expect(session).toEqual({ accessToken: 'abc', user })
    expect(fetchMock).toHaveBeenCalledWith(
      '/api/auth/refresh',
      expect.objectContaining({ method: 'POST', credentials: 'include' }),
    )
  })
})

describe('logoutHotelUser', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
    hotelSessionStore.clear()
  })

  function startSession() {
    hotelSessionStore.setSession({ accessToken: 'abc', user: { id: 1 } as HotelUser })
  }

  it('calls the API with the token, clears the session and goes to the login', async () => {
    startSession()
    const fetchMock = vi.fn().mockResolvedValue(new Response(null, { status: 204 }))
    vi.stubGlobal('fetch', fetchMock)
    const navigate = vi.fn()
    setLoginNavigator(navigate)

    await logoutHotelUser()

    expect(fetchMock).toHaveBeenCalledWith(
      '/api/auth/logout',
      expect.objectContaining({
        method: 'POST',
        credentials: 'include',
        headers: expect.objectContaining({ Authorization: 'Bearer abc' }) as unknown,
      }),
    )
    expect(hotelSessionStore.getSession()).toBeNull()
    expect(navigate).toHaveBeenCalledWith('/login')
  })

  it('leaves anyway when the API cannot be reached', async () => {
    startSession()
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))
    const navigate = vi.fn()
    setLoginNavigator(navigate)

    await logoutHotelUser()

    expect(hotelSessionStore.getSession()).toBeNull()
    expect(navigate).toHaveBeenCalledWith('/login')
  })
})
