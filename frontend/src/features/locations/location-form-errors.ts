import { ApiError } from '../../shared/api'

export const LOCATION_FORM_FIELDS = ['name', 'address'] as const

/** True when the API rejected the request because of a field: the form already shows it there. */
export function isLocationFieldError(error: unknown): boolean {
  return (
    error instanceof ApiError && LOCATION_FORM_FIELDS.some((field) => error.fieldMessage(field))
  )
}
