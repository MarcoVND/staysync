import { afterEach, describe, expect, it, vi } from 'vitest'

import { ApiError } from './api-error'
import { apiDownload, apiGet, apiRequest } from './client'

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

  it('parses the API error envelope into code, message and details', async () => {
    mockFetch(422, {
      code: 'validation_error',
      message: 'Los datos enviados no son válidos',
      details: { email: ['Este campo es obligatorio'] },
    })

    const error = await apiGet('/auth/login').catch((caught: unknown) => caught)

    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({
      status: 422,
      code: 'validation_error',
      message: 'Los datos enviados no son válidos',
      details: { email: ['Este campo es obligatorio'] },
    })
  })

  it('uses a null details and a generic code when the body is not the envelope', async () => {
    mockFetch(502, '<html>Bad gateway</html>')

    const error = (await apiGet('/health').catch((caught: unknown) => caught)) as ApiError

    expect(error).toBeInstanceOf(ApiError)
    expect(error.code).toBe('unknown_error')
    expect(error.details).toBeNull()
    expect(error.message).toBe('La API respondió con el código 502.')
  })
})

describe('forms and files', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('sends a FormData as it is and lets the browser write its Content-Type', async () => {
    const fetchMock = mockFetch(201, { id: 1 })
    const form = new FormData()
    form.set('description', 'Fuga')

    await apiRequest('/mantenimiento', { method: 'POST', body: form })

    const init = fetchMock.mock.calls[0]?.[1] as RequestInit
    expect(init.body).toBe(form)
    expect(new Headers(init.headers).has('Content-Type')).toBe(false)
  })

  it('downloads a file as a blob, and a failure is an ApiError', async () => {
    mockFetch(200, 'foto')
    expect(await (await apiDownload('/foto')).text()).toBe('"foto"')

    mockFetch(404, { code: 'not_found', message: 'No se encontró', details: null })
    const error = await apiDownload('/foto').catch((caught: unknown) => caught)
    expect(error).toMatchObject({ status: 404, code: 'not_found' })
  })
})
