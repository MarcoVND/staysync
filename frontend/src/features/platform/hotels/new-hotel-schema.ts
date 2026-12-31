import { z } from 'zod'

import { hotelFormSchema } from './hotel-form-schema'
import type { NewHotelInput } from './hotels-api'

const MAX_SLUG_LENGTH = 60
const MAX_MANAGER_NAME_LENGTH = 120
const MAX_EMAIL_LENGTH = 160
/** Same rule as `validate_hotel_slug` and the CHECK `hotels_slug_format`. */
export const SLUG_PATTERN = /^[a-z0-9]+(-[a-z0-9]+)*$/
export const SLUG_FORMAT_MESSAGE = 'Usa solo minúsculas, números y guiones, sin espacios (por ejemplo hotel-sol)'

/** The policies and extra charges `provision_hotel()` creates; shown in the summary before confirming. */
export const DEFAULT_POLICIES: readonly [string, string][] = [
  ['Anticipo', '50 % del total'],
  ['Apartado sin anticipo', '24 horas'],
  ['Vigencia del anticipo para reprogramar', '3 meses'],
  ['Check-in', '15:00'],
  ['Check-out', '12:00'],
]
export const DEFAULT_EXTRA_CHARGES = ['Persona adicional', 'Salida tardía', 'Mascota', 'Daños'] as const

export const INITIAL_STATUS_OPTIONS = [
  { value: 'trial', label: 'Prueba' },
  { value: 'active', label: 'Activo' },
] as const

export const newHotelSchema = hotelFormSchema.extend({
  slug: z
    .string()
    .trim()
    .min(1, 'Escribe el identificador del hotel')
    .max(MAX_SLUG_LENGTH, `El identificador no puede tener más de ${MAX_SLUG_LENGTH} caracteres`)
    .regex(SLUG_PATTERN, SLUG_FORMAT_MESSAGE),
  timezone: z.string().min(1, 'Selecciona la zona horaria del hotel'),
  status: z.enum(['trial', 'active']),
  manager_full_name: z
    .string()
    .trim()
    .min(1, 'Escribe el nombre del gerente')
    .max(MAX_MANAGER_NAME_LENGTH, `El nombre no puede tener más de ${MAX_MANAGER_NAME_LENGTH} caracteres`),
  manager_email: z
    .string()
    .trim()
    .min(1, 'Escribe el correo del gerente')
    .max(MAX_EMAIL_LENGTH, `El correo no puede tener más de ${MAX_EMAIL_LENGTH} caracteres`)
    .pipe(z.email('Escribe un correo válido, por ejemplo nombre@hotel.mx')),
})

export type NewHotelFormValues = z.input<typeof newHotelSchema>
export type NewHotelFormOutput = z.output<typeof newHotelSchema>

export const NEW_HOTEL_FIELDS = [
  'name',
  'slug',
  'timezone',
  'status',
  'contact_email',
  'contact_phone',
  'manager_full_name',
  'manager_email',
] as const

export const EMPTY_NEW_HOTEL: NewHotelFormValues = {
  name: '',
  slug: '',
  timezone: 'America/Mexico_City',
  status: 'trial',
  contact_email: '',
  contact_phone: '',
  manager_full_name: '',
  manager_email: '',
}

/** «Hotel Sol de Pátzcuaro» → «hotel-sol-de-patzcuaro»: the identifier suggested from the name. */
export function suggestSlug(name: string): string {
  return name
    .normalize('NFKD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, MAX_SLUG_LENGTH)
    .replace(/-+$/, '')
}

export function newHotelInput(values: NewHotelFormOutput): NewHotelInput {
  return {
    name: values.name,
    slug: values.slug,
    timezone: values.timezone,
    status: values.status,
    contact_email: values.contact_email || null,
    contact_phone: values.contact_phone || null,
    manager_full_name: values.manager_full_name,
    manager_email: values.manager_email,
  }
}
