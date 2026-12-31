import { z } from 'zod'

import type { HotelUpdateInput, PlatformHotel } from './hotels-api'

const MAX_NAME_LENGTH = 120
const MAX_EMAIL_LENGTH = 160
const MAX_PHONE_LENGTH = 30
const MIN_PHONE_DIGITS = 7
const PHONE_CHARACTERS = /^[0-9+()\-.\s]+$/

/** The same rules as the API (`hotel_field_rules.py`); the contact fields may stay empty. */
export const hotelFormSchema = z.object({
  name: z
    .string()
    .trim()
    .min(1, 'Escribe el nombre del hotel')
    .max(MAX_NAME_LENGTH, `El nombre no puede tener más de ${MAX_NAME_LENGTH} caracteres`),
  contact_email: z
    .string()
    .trim()
    .max(MAX_EMAIL_LENGTH, `El correo no puede tener más de ${MAX_EMAIL_LENGTH} caracteres`)
    .refine((value) => value === '' || z.email().safeParse(value).success, 'Escribe un correo válido'),
  contact_phone: z
    .string()
    .trim()
    .max(MAX_PHONE_LENGTH, `El teléfono no puede tener más de ${MAX_PHONE_LENGTH} caracteres`)
    .refine(
      (value) =>
        value === '' ||
        (PHONE_CHARACTERS.test(value) && (value.match(/\d/g)?.length ?? 0) >= MIN_PHONE_DIGITS),
      `El teléfono debe tener al menos ${MIN_PHONE_DIGITS} dígitos`,
    ),
})

export type HotelFormValues = z.input<typeof hotelFormSchema>
export type HotelFormOutput = z.output<typeof hotelFormSchema>

export const HOTEL_FORM_FIELDS = ['name', 'contact_email', 'contact_phone'] as const

export function hotelToFormValues(hotel: PlatformHotel): HotelFormValues {
  return {
    name: hotel.name,
    contact_email: hotel.contact_email ?? '',
    contact_phone: hotel.contact_phone ?? '',
  }
}

export function formValuesToInput(values: HotelFormOutput): HotelUpdateInput {
  return {
    name: values.name,
    contact_email: values.contact_email || null,
    contact_phone: values.contact_phone || null,
  }
}
