import { afterEach, describe, expect, it, vi } from 'vitest'

import { ApiError } from './api-error'
import { isConnectionError } from './connection-error'

describe('isConnectionError', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('is true for a failed fetch and a chunk that did not download', () => {
    expect(isConnectionError(new TypeError('Failed to fetch'))).toBe(true)
    expect(isConnectionError(new Error('Failed to fetch dynamically imported module: /a.js'))).toBe(true)
  })

  it('is true whenever the browser is offline', () => {
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false)

    expect(isConnectionError(new Error('x'))).toBe(true)
  })

  it('is false for API answers and other errors', () => {
    expect(isConnectionError(new ApiError(500, undefined))).toBe(false)
    expect(isConnectionError(new Error('boom'))).toBe(false)
  })
})
