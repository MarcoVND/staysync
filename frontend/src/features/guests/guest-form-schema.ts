import { z } from 'zod'

import type { Guest, GuestInput } from './guests-api'

const MAX_NAME_LENGTH = 150
const MAX_PHONE_LENGTH = 30
const MAX_EMAIL_LENGTH = 160
const MAX_ORIGIN_LENGTH = 120
const MAX_NOTES_LENGTH = 1000
const MIN_PHONE_DIGITS = 7
const PHONE_CHARACTERS = /^[0-9+()\-.\s]+$/

function digitsOf(value: string): number {
  return value.replace(/\D/g, '').length
}

export const guestFormSchema = z.object({
  full_name: z
    .string()
    .trim()
    .min(1, 'Escribe el nombre del huésped')
    .max(MAX_NAME_LENGTH, `El nombre no puede tener más de ${String(MAX_NAME_LENGTH)} caracteres`),
  phone: z
    .string()
    .trim()
    .min(1, 'Escribe el teléfono del huésped')
    .max(MAX_PHONE_LENGTH, `El teléfono no puede tener más de ${String(MAX_PHONE_LENGTH)} caracteres`)
    .refine(
      (value) => PHONE_CHARACTERS.test(value) && digitsOf(value) >= MIN_PHONE_DIGITS,
      `El teléfono debe tener al menos ${String(MIN_PHONE_DIGITS)} dígitos`,
    ),
  // Optional: an empty email is allowed (the receipt is printed).
  email: z
    .string()
    .trim()
    .max(MAX_EMAIL_LENGTH, `El correo no puede tener más de ${String(MAX_EMAIL_LENGTH)} caracteres`)
    .refine((value) => value === '' || z.email().safeParse(value).success, 'Escribe un correo válido'),
  origin: z
    .string()
    .trim()
    .max(MAX_ORIGIN_LENGTH, `La procedencia no puede tener más de ${String(MAX_ORIGIN_LENGTH)} caracteres`),
  notes: z
    .string()
    .trim()
    .max(MAX_NOTES_LENGTH, `Las notas no pueden tener más de ${String(MAX_NOTES_LENGTH)} caracteres`),
})

export type GuestFormValues = z.input<typeof guestFormSchema>

export const EMPTY_GUEST_FORM_VALUES: GuestFormValues = {
  full_name: '',
  phone: '',
  email: '',
  origin: '',
  notes: '',
}

export const SERVER_GUEST_FIELDS = ['full_name', 'phone', 'email', 'origin', 'notes'] as const

export function guestToFormValues(guest: Guest): GuestFormValues {
  return {
    full_name: guest.full_name,
    phone: guest.phone,
    email: guest.email ?? '',
    origin: guest.origin ?? '',
    notes: guest.notes ?? '',
  }
}

function blankToNull(value: string): string | null {
  const trimmed = value.trim()
  return trimmed === '' ? null : trimmed
}

/** The values of the form as the API takes them: trimmed, with the empty optional ones as `null`. */
export function formValuesToGuestInput(values: GuestFormValues): GuestInput {
  return {
    full_name: values.full_name.trim(),
    phone: values.phone.trim(),
    email: blankToNull(values.email),
    origin: blankToNull(values.origin),
    notes: blankToNull(values.notes),
  }
}

/** True when nothing has been typed in the form yet. */
export function isGuestFormEmpty(values: GuestFormValues): boolean {
  return Object.values(values).every((value) => value.trim() === '')
}
