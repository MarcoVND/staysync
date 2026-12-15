import { afterEach, describe, expect, it, vi } from 'vitest'

import { requestHotelRefresh } from './hotel-session'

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
