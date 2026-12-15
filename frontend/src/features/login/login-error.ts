import { ApiError, isConnectionError } from '../../shared/api'

export const INVALID_CREDENTIALS_MESSAGE = 'Correo o contraseña incorrectos'
const CONNECTION_MESSAGE = 'No pudimos conectar con el servidor. Revisa tu conexión e inténtalo de nuevo.'
const UNEXPECTED_MESSAGE = 'No pudimos iniciar sesión. Inténtalo de nuevo en unos minutos.'

export interface LoginFailure {
  message: string
  /** A suspended or cancelled hotel is shown as a danger notice. */
  hotelUnavailable: boolean
}

/**
 * Message for a failed login. A 401 is always the same generic text (it never says which of the
 * two was wrong); the 429 and 403 messages come from the API, which already writes them in Spanish.
 */
export function loginFailureFrom(error: unknown): LoginFailure {
  if (error instanceof ApiError) {
    if (error.status === 401) return { message: INVALID_CREDENTIALS_MESSAGE, hotelUnavailable: false }
    if (error.status === 429 || (error.status === 403 && error.code === 'hotel_unavailable')) {
      return { message: error.message, hotelUnavailable: error.status === 403 }
    }
    return { message: UNEXPECTED_MESSAGE, hotelUnavailable: false }
  }
  return {
    message: isConnectionError(error) ? CONNECTION_MESSAGE : UNEXPECTED_MESSAGE,
    hotelUnavailable: false,
  }
}
