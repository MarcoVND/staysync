import { vi } from 'vitest'

export function jsonResponse(status: number, body?: unknown) {
  return new Response(body === undefined ? null : JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

export function errorBody(code: string, message: string, details: unknown = null) {
  return { code, message, details }
}

export const RESET_SUMMARY = {
  purpose: 'password_reset',
  hotel_name: 'Hotel Real del Gorrión',
  user_full_name: 'Ana López',
  email: 'ana@hotel.mx',
}

export const SETUP_SUMMARY = { ...RESET_SUMMARY, purpose: 'account_setup', user_full_name: 'Luis Pérez' }

export interface RecordedCall {
  url: string
  method: string
  body: unknown
}

/** Replaces `fetch`: each handler answers one URL path (`METHOD path`) and the calls are recorded. */
export function stubApi(handlers: Record<string, () => Response | Promise<Response>>) {
  const calls: RecordedCall[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn((url: string, init?: RequestInit) => {
      const method = init?.method ?? 'GET'
      const path = url.replace(/^\/api/, '')
      calls.push({
        url: path,
        method,
        body: typeof init?.body === 'string' ? (JSON.parse(init.body) as unknown) : undefined,
      })
      const handler = handlers[`${method} ${path.split('?')[0] ?? path}`]
      if (!handler) throw new Error(`Unexpected request: ${method} ${path}`)
      return Promise.resolve(handler())
    }),
  )
  return calls
}
