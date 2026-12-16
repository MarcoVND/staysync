import { ApiError } from '../../shared/api'
import { EXTRA_CHARGE_FORM_FIELDS } from './extra-charge-form-schema'

/** True when the API rejected the request because of a field: the form already shows it there. */
export function isExtraChargeFieldError(error: unknown): boolean {
  return (
    error instanceof ApiError &&
    EXTRA_CHARGE_FORM_FIELDS.some((field) => error.fieldMessage(field))
  )
}
