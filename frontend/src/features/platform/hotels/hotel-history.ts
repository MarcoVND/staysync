import { HOTEL_STATUS_APPEARANCE, type HotelStatus } from '../../../shared/design-system'
import type { PlatformLogEntry } from './hotels-api'

/** Spanish names of the platform log actions about a hotel; an unknown one is shown as it comes. */
const ACTION_LABELS: Record<string, string> = {
  hotel_created: 'Alta del hotel',
  hotel_updated: 'Datos del hotel editados',
  hotel_suspended: 'Hotel suspendido',
  hotel_reactivated: 'Hotel reactivado',
  hotel_cancelled: 'Hotel cancelado',
  manager_invited: 'Gerente invitado',
  manager_invitation_resent: 'Invitación al gerente reenviada',
  support_access: 'Entrada en modo soporte',
  support_access_end: 'Salida del modo soporte',
}

/** In display order: the log stores JSON whose keys come back sorted by the database. */
const FIELD_LABELS: Record<string, string> = {
  name: 'Nombre',
  slug: 'Identificador',
  status: 'Estado',
  timezone: 'Zona horaria',
  contact_email: 'Correo de contacto',
  contact_phone: 'Teléfono de contacto',
  reason: 'Motivo',
  full_name: 'Gerente',
  email: 'Correo del gerente',
}

const EMPTY_VALUE = 'vacío'
export const AUTOMATIC_ACTOR = 'StaySync (automático)'

export function actionLabel(action: string): string {
  return ACTION_LABELS[action] ?? action
}

function isEmpty(value: unknown): boolean {
  return value === null || value === undefined || value === ''
}

function valueText(field: string, value: unknown): string {
  if (isEmpty(value)) return EMPTY_VALUE
  if (field === 'status' && typeof value === 'string' && value in HOTEL_STATUS_APPEARANCE) {
    return HOTEL_STATUS_APPEARANCE[value as HotelStatus].label
  }
  return typeof value === 'string' ? value : JSON.stringify(value)
}

/**
 * «Nombre: Hotel A → Hotel B», one line per changed field the panel knows how to name. A field the
 * entry did not have before (everything on creation, the reason of a status change) is listed only
 * with its value, and only if it has one: «Estado: Prueba», «Motivo: Falta de pago».
 */
export function changeLines(entry: PlatformLogEntry): string[] {
  const after = entry.new_values ?? {}
  const before = entry.old_values ?? {}
  return Object.keys(FIELD_LABELS)
    .filter((field) => field in after)
    .filter((field) => field in before || !isEmpty(after[field]))
    .map((field) =>
      field in before
        ? `${FIELD_LABELS[field]}: ${valueText(field, before[field])} → ${valueText(field, after[field])}`
        : `${FIELD_LABELS[field]}: ${valueText(field, after[field])}`,
    )
}
