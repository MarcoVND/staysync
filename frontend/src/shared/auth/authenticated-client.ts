import { ApiError, apiDownload, apiOpenStream, apiRequest, type ApiRequestInit } from '../api'
import type { Session, SessionStore } from './session-store'

/** Why the user went back to the login (the `motivo` query parameter of `/login`). */
export type SessionLostReason = 'sesion-expirada' | 'hotel-suspendido'

export const HOTEL_UNAVAILABLE_CODE = 'hotel_unavailable'

export function reasonFromError(error: ApiError): SessionLostReason {
  return error.code === HOTEL_UNAVAILABLE_CODE ? 'hotel-suspendido' : 'sesion-expirada'
}

export interface AuthenticatedClientOptions<TUser> {
  store: SessionStore<TUser>
  /** Exchanges the httpOnly refresh cookie for a new session. Rejects with an ApiError if it cannot. */
  refresh: () => Promise<Session<TUser>>
  /** Called after the session was cleared because it cannot continue. */
  onSessionLost: (reason: SessionLostReason) => void
}

export interface AuthenticatedClient {
  /** Request with `Authorization: Bearer`; on a 401, refresh ONCE and repeat the request. */
  request: <T>(path: string, init?: ApiRequestInit) => Promise<T>
  /**
   * GET a private file with the same `Bearer` and the same refresh-once on a 401. An `<img src>` cannot send
   * the token: show the blob with `BlobImage`.
   */
  download: (path: string, init?: { signal?: AbortSignal }) => Promise<Blob>
  /**
   * GET that stays open (server-sent events), with the same `Bearer` and the same refresh-once on a 401.
   * The body is not read: the caller reads `response.body` and aborts with `init.signal`.
   */
  openStream: (path: string, init?: { signal?: AbortSignal }) => Promise<Response>
  /** Recover the session from the refresh cookie (app opened or reloaded). False if there is none. */
  restoreSession: () => Promise<{ restored: true } | { restored: false; reason: SessionLostReason }>
}

const UNAUTHORIZED = 401
const FORBIDDEN = 403

export function createAuthenticatedClient<TUser>(
  options: AuthenticatedClientOptions<TUser>,
): AuthenticatedClient {
  const { store, refresh, onSessionLost } = options
  let refreshInFlight: Promise<Session<TUser>> | null = null

  /** One refresh at a time: every concurrent 401 waits for the same one. */
  function refreshOnce(): Promise<Session<TUser>> {
    refreshInFlight ??= refresh()
      .then((session) => {
        store.setSession(session)
        return session
      })
      .finally(() => {
        refreshInFlight = null
      })
    return refreshInFlight
  }

  function loseSession(reason: SessionLostReason) {
    store.clear()
    onSessionLost(reason)
  }

  /** Sends the request with a given token (or none). */
  type Sender<T> = (accessToken: string | null) => Promise<T>

  function authorization(accessToken: string | null): Record<string, string> {
    return accessToken === null ? {} : { Authorization: `Bearer ${accessToken}` }
  }

  function request<T>(path: string, init?: ApiRequestInit): Promise<T> {
    return execute<T>((accessToken) =>
      apiRequest<T>(path, { ...init, headers: { ...init?.headers, ...authorization(accessToken) } }),
    )
  }

  function download(path: string, init?: { signal?: AbortSignal }): Promise<Blob> {
    return execute((accessToken) =>
      apiDownload(path, { signal: init?.signal, headers: authorization(accessToken) }),
    )
  }

  function openStream(path: string, init?: { signal?: AbortSignal }): Promise<Response> {
    return execute((accessToken) =>
      apiOpenStream(path, { signal: init?.signal, headers: authorization(accessToken) }),
    )
  }

  async function execute<T>(send: Sender<T>): Promise<T> {
    const usedToken = store.getSession()?.accessToken ?? null
    try {
      return await send(usedToken)
    } catch (error) {
      if (!(error instanceof ApiError)) throw error
      if (error.status === FORBIDDEN && error.code === HOTEL_UNAVAILABLE_CODE) {
        loseSession('hotel-suspendido')
        throw error
      }
      if (error.status !== UNAUTHORIZED) throw error
      return await retryAfterRefresh<T>(send, usedToken, error)
    }
  }

  async function retryAfterRefresh<T>(
    send: Sender<T>,
    usedToken: string | null,
    unauthorized: ApiError,
  ): Promise<T> {
    // Another request may already have refreshed while this one was in flight: use that token.
    const currentToken = store.getSession()?.accessToken ?? null
    let freshToken = currentToken
    if (currentToken === null || currentToken === usedToken) {
      try {
        freshToken = (await refreshOnce()).accessToken
      } catch (refreshError) {
        if (refreshError instanceof ApiError) {
          loseSession(reasonFromError(refreshError))
          throw unauthorized
        }
        throw refreshError
      }
    }
    try {
      return await send(freshToken)
    } catch (error) {
      // Only ONE refresh per request: a second 401 means the session is over.
      if (error instanceof ApiError) {
        if (error.status === UNAUTHORIZED) loseSession('sesion-expirada')
        if (error.status === FORBIDDEN && error.code === HOTEL_UNAVAILABLE_CODE) {
          loseSession('hotel-suspendido')
        }
      }
      throw error
    }
  }

  async function restoreSession() {
    if (store.getSession() !== null) return { restored: true } as const
    try {
      await refreshOnce()
      return { restored: true } as const
    } catch (error) {
      if (error instanceof ApiError) {
        store.clear()
        return { restored: false, reason: reasonFromError(error) } as const
      }
      throw error
    }
  }

  return { request, download, openStream, restoreSession }
}
