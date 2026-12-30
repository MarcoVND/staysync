import { useCallback, useEffect, useState } from 'react'

import { ApiError, isConnectionError } from '../../shared/api'
import type { LinkSummary } from './password-api'

export type AuthTokenState<TSummary extends LinkSummary> =
  | { status: 'loading' }
  | { status: 'ready'; summary: TSummary }
  /** 404 (unknown) or 410 (expired, used, user or hotel no longer available): ask for another link. */
  | { status: 'unusable'; message: string }
  | { status: 'failed'; message: string }

export const MISSING_TOKEN_MESSAGE = 'El enlace no es válido'
const CONNECTION_MESSAGE =
  'No pudimos conectar con el servidor. Revisa tu conexión e inténtalo de nuevo.'
const UNEXPECTED_MESSAGE = 'No pudimos abrir el enlace. Inténtalo de nuevo en unos minutos.'

function stateFromError(error: unknown): AuthTokenState<never> {
  if (error instanceof ApiError && (error.status === 404 || error.status === 410)) {
    return { status: 'unusable', message: error.message }
  }
  return { status: 'failed', message: isConnectionError(error) ? CONNECTION_MESSAGE : UNEXPECTED_MESSAGE }
}

/**
 * Validates the token of the link with the API when the page opens. `retry` asks again.
 * `fetchSummary` must be a stable function (a new one asks again).
 */
export function useAuthTokenSummary<TSummary extends LinkSummary>(
  token: string | null,
  fetchSummary: (token: string, signal?: AbortSignal) => Promise<TSummary>,
): {
  state: AuthTokenState<TSummary>
  retry: () => void
} {
  const [attempt, setAttempt] = useState(0)
  const [state, setState] = useState<AuthTokenState<TSummary>>({ status: 'loading' })

  useEffect(() => {
    if (!token) return
    const controller = new AbortController()
    fetchSummary(token, controller.signal)
      .then((summary) => {
        setState({ status: 'ready', summary })
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) setState(stateFromError(error))
      })
    return () => {
      controller.abort()
    }
  }, [token, attempt, fetchSummary])

  const retry = useCallback(() => {
    setState({ status: 'loading' })
    setAttempt((value) => value + 1)
  }, [])

  if (!token) return { state: { status: 'unusable', message: MISSING_TOKEN_MESSAGE }, retry }
  return { state, retry }
}
