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

const FIELD_LABELS: Record<string, string> = {
  name: 'Nombre',
  contact_email: 'Correo de contacto',
  contact_phone: 'Teléfono de contacto',
  status: 'Estado',
}

const EMPTY_VALUE = 'vacío'
export const AUTOMATIC_ACTOR = 'StaySync (automático)'

export function actionLabel(action: string): string {
  return ACTION_LABELS[action] ?? action
}

function valueText(value: unknown): string {
  if (value === null || value === undefined || value === '') return EMPTY_VALUE
  return typeof value === 'string' ? value : JSON.stringify(value)
}

/** «Nombre: Hotel A → Hotel B», one line per changed field the panel knows how to name. */
export function changeLines(entry: PlatformLogEntry): string[] {
  const after = entry.new_values ?? {}
  const before = entry.old_values ?? {}
  return Object.keys(after)
    .filter((field) => field in FIELD_LABELS)
    .map((field) => `${FIELD_LABELS[field]}: ${valueText(before[field])} → ${valueText(after[field])}`)
}
