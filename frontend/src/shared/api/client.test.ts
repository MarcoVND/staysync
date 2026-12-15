import { afterEach, describe, expect, it, vi } from 'vitest'

import { ApiError } from './api-error'
import { apiGet } from './client'

function mockFetch(status: number, body: unknown) {
  const fetchMock = vi.fn().mockResolvedValue(
    new Response(JSON.stringify(body), {
      status,
      headers: { 'Content-Type': 'application/json' },
    }),
  )
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

describe('apiGet', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('requests the path under the API base URL and returns the parsed JSON', async () => {
    const fetchMock = mockFetch(200, { status: 'ok' })

    const result = await apiGet<{ status: string }>('/health')

    expect(result).toEqual({ status: 'ok' })
    expect(fetchMock).toHaveBeenCalledWith(
      '/api/health',
      expect.objectContaining({ method: 'GET' }),
    )
  })

  it('throws an ApiError with the status and body when the response is not ok', async () => {
    mockFetch(503, { status: 'degraded' })

    const error = await apiGet('/health').catch((caught: unknown) => caught)

    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({ status: 503, body: { status: 'degraded' } })
  })
})
