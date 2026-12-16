import { ApiError } from '../../shared/api'
import { SEASON_FORM_FIELDS } from './season-form-schema'

/** The messages of the API (422 and 409) that appear next to a field of the form of a season. */
export function isSeasonFieldError(error: unknown, roomTypeIds: readonly number[]): boolean {
  if (!(error instanceof ApiError)) return false
  return (
    SEASON_FORM_FIELDS.some((field) => error.fieldMessage(field)) ||
    roomTypeIds.some((id) => error.fieldMessage(`rates.${id}`))
  )
}
