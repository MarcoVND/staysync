import { ApiError } from '../../shared/api'
import { ROOM_FORM_FIELDS } from './room-form-schema'
import { ROOM_HAS_ACTIVE_RESERVATIONS, type HoldingReservation } from './rooms-api'

/** True when the API rejected the request because of a field: the form already shows it there. */
export function isRoomFieldError(error: unknown): boolean {
  return error instanceof ApiError && ROOM_FORM_FIELDS.some((field) => error.fieldMessage(field))
}

/**
 * The reservations that hold the room, when the API refused with its 409 (deactivating or moving
 * it); `undefined` for any other error.
 */
export function holdingReservationsOf(error: unknown): HoldingReservation[] | undefined {
  if (!(error instanceof ApiError) || error.code !== ROOM_HAS_ACTIVE_RESERVATIONS) return undefined
  const reservations = error.details?.reservations
  if (!Array.isArray(reservations)) return undefined
  return reservations.filter(
    (reservation): reservation is HoldingReservation =>
      typeof reservation === 'object' &&
      reservation !== null &&
      typeof (reservation as HoldingReservation).id === 'number' &&
      typeof (reservation as HoldingReservation).folio === 'string',
  )
}
