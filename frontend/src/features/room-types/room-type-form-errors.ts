import { ApiError } from '../../shared/api'
import { ROOM_TYPE_FORM_FIELDS } from './room-type-form-schema'

/** True when the API rejected the request because of a field: the form already shows it there. */
export function isRoomTypeFieldError(error: unknown): boolean {
  return (
    error instanceof ApiError && ROOM_TYPE_FORM_FIELDS.some((field) => error.fieldMessage(field))
  )
}
