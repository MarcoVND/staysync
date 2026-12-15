import { ApiError } from '../../shared/api'

export const EMAIL_UNAVAILABLE_CODE = 'email_unavailable'
export const SERVER_FIELDS = ['full_name', 'email', 'role', 'location_id'] as const

export const SESSIONS_WILL_CLOSE_MESSAGE = 'Se cerrarán sus sesiones abiertas'

/** True when the API rejected the request because of a field: the form already shows it there. */
export function isFieldError(error: unknown): boolean {
  if (!(error instanceof ApiError)) return false
  return (
    error.code === EMAIL_UNAVAILABLE_CODE ||
    SERVER_FIELDS.some((field) => error.fieldMessage(field))
  )
}
