import { afterEach, describe, expect, it, vi } from 'vitest'

import {
  hotelClient,
  hotelSessionStore,
  loginHotelUser,
  logoutHotelUser,
  refreshHotelUser,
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

describe('loginHotelUser', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
    hotelSessionStore.clear()
  })

  it('stores the session in memory with the access token and the user', async () => {
    const user = { id: 1, hotel_name: 'Hotel Real del Gorrión' }
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ access_token: 'abc', token_type: 'bearer', expires_in: 900, user }), {
          status: 200,
          headers: { 'Content-Type': 'application/json' },
        }),
      ),
    )

    await loginHotelUser({ email: 'ana@hotel.mx', password: 'x' })

    expect(hotelSessionStore.getSession()).toEqual({ accessToken: 'abc', user })
  })

  it('leaves the store empty when the API refuses', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ code: 'invalid_credentials', message: 'Correo o contraseña incorrectos', details: null }), {
          status: 401,
          headers: { 'Content-Type': 'application/json' },
        }),
      ),
    )

    await expect(loginHotelUser({ email: 'ana@hotel.mx', password: 'x' })).rejects.toMatchObject({
      status: 401,
    })
    expect(hotelSessionStore.getSession()).toBeNull()
  })
})

describe('refreshHotelUser', () => {
  const OLD_USER = { id: 1, full_name: 'Ana López', hotel_timezone: 'America/Mexico_City' } as HotelUser

  afterEach(() => {
    vi.restoreAllMocks()
    hotelSessionStore.clear()
  })

  it('reads /auth/me and keeps the same access token with the new user', async () => {
    hotelSessionStore.setSession({ accessToken: 'token', user: OLD_USER })
    const request = vi
      .spyOn(hotelClient, 'request')
      .mockResolvedValue({ ...OLD_USER, hotel_timezone: 'America/Cancun' })

    const user = await refreshHotelUser()

    expect(request).toHaveBeenCalledWith('/auth/me')
    expect(user?.hotel_timezone).toBe('America/Cancun')
    expect(hotelSessionStore.getSession()).toEqual({
      accessToken: 'token',
      user: { ...OLD_USER, hotel_timezone: 'America/Cancun' },
    })
  })

  it('does nothing without a session', async () => {
    const request = vi.spyOn(hotelClient, 'request')

    expect(await refreshHotelUser()).toBeNull()
    expect(request).not.toHaveBeenCalled()
  })

  it('does not bring a session back if the user left while the request was on its way', async () => {
    hotelSessionStore.setSession({ accessToken: 'token', user: OLD_USER })
    vi.spyOn(hotelClient, 'request').mockImplementation(async () => {
      hotelSessionStore.clear()
      return OLD_USER
    })

    expect(await refreshHotelUser()).toBeNull()
    expect(hotelSessionStore.getSession()).toBeNull()
  })
})
