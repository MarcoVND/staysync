import { API_URL } from '../config/env'
import { ApiError } from './api-error'

async function readBody(response: Response): Promise<unknown> {
  const text = await response.text()
  if (text === '') return undefined
  try {
    return JSON.parse(text) as unknown
  } catch {
    return text
  }
}

export interface ApiRequestInit {
  method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'
  /** Sent as JSON, except a `FormData` (a form with files), which goes as `multipart/form-data`. */
  body?: unknown
  headers?: Record<string, string>
  /** `include` sends and stores the httpOnly session cookie (auth endpoints only). */
  credentials?: RequestCredentials
  signal?: AbortSignal
}

/** Request `path` (relative to the API base URL) and return the parsed JSON body typed as `T`. */
export async function apiRequest<T>(path: string, init: ApiRequestInit = {}): Promise<T> {
  const { body, headers, ...rest } = init
  // The browser writes the `Content-Type` of a FormData itself: only it knows the boundary.
  const isForm = body instanceof FormData
  const response = await fetch(`${API_URL}${path}`, {
    ...rest,
    method: init.method ?? 'GET',
    headers: {
      Accept: 'application/json',
      ...(body === undefined || isForm ? {} : { 'Content-Type': 'application/json' }),
      ...headers,
    },
    body: body === undefined ? undefined : isForm ? body : JSON.stringify(body),
  })
  const parsed = await readBody(response)
  if (!response.ok) throw new ApiError(response.status, parsed)
  return parsed as T
}

/** GET `path` (relative to the API base URL) and return the parsed JSON body typed as `T`. */
export function apiGet<T>(path: string, init?: RequestInit): Promise<T> {
  return apiRequest<T>(path, {
    method: 'GET',
    signal: init?.signal ?? undefined,
    headers: init?.headers as Record<string, string> | undefined,
  })
}

/** GET a private file (a photo) as a `Blob`. A non-2xx answer is an `ApiError`, like in `apiRequest`. */
export async function apiDownload(
  path: string,
  init: Pick<ApiRequestInit, 'headers' | 'signal'> = {},
): Promise<Blob> {
  const response = await fetch(`${API_URL}${path}`, {
    method: 'GET',
    signal: init.signal,
    headers: init.headers,
  })
  if (!response.ok) throw new ApiError(response.status, await readBody(response))
  return response.blob()
}

/**
 * Open a response that is read as a stream (server-sent events) and return it without reading the body.
 * A non-2xx answer is an `ApiError`, like in `apiRequest`. The caller aborts it with `init.signal`.
 */
export async function apiOpenStream(
  path: string,
  init: Pick<ApiRequestInit, 'headers' | 'signal'> = {},
): Promise<Response> {
  const response = await fetch(`${API_URL}${path}`, {
    method: 'GET',
    signal: init.signal,
    headers: { Accept: 'text/event-stream', 'Cache-Control': 'no-cache', ...init.headers },
  })
  if (!response.ok) throw new ApiError(response.status, await readBody(response))
  return response
}
