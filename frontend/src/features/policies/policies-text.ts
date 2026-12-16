import { formatDateTime } from '../../shared/format'
import type { Policies } from './policies-api'

/**
 * «Último cambio: Ana López, 14 dic 2026, 10:30», in the time zone the hotel has now. While nobody
 * has changed the values the hotel started with, it says so instead.
 */
export function lastChangeText(policies: Policies): string {
  if (policies.updated_by === null) return 'Aún no se han cambiado los valores iniciales.'
  return `Último cambio: ${policies.updated_by.full_name}, ${formatDateTime(policies.updated_at, policies.timezone)}`
}
