import { ApiError, isConnectionError } from '../../shared/api'

const CONNECTION_MESSAGE =
  'No pudimos conectar con el servidor. Revisa tu conexión e inténtalo de nuevo.'

/** The 409 and 429 texts come from the API, already in Spanish; anything else gets `fallback`. */
export function platformErrorMessage(error: unknown, fallback: string): string {
  if (error instanceof ApiError) {
    return error.status === 409 || error.status === 429 ? error.message : fallback
  }
  return isConnectionError(error) ? CONNECTION_MESSAGE : fallback
}

export function isExpiredLogin(error: unknown): boolean {
  return error instanceof ApiError && error.status === 401
}
