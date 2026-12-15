import { z } from 'zod'

import type { HotelRole } from '../../shared/auth'

const ROLES = ['manager', 'receptionist', 'housekeeping'] as const satisfies readonly HotelRole[]
const MAX_NAME_LENGTH = 120
const MAX_EMAIL_LENGTH = 160

export const userFormSchema = z
  .object({
    full_name: z
      .string()
      .trim()
      .min(1, 'Escribe el nombre del usuario')
      .max(MAX_NAME_LENGTH, `El nombre no puede tener más de ${MAX_NAME_LENGTH} caracteres`),
    email: z
      .string()
      .trim()
      .min(1, 'Escribe el correo electrónico')
      .max(MAX_EMAIL_LENGTH, `El correo no puede tener más de ${MAX_EMAIL_LENGTH} caracteres`)
      .pipe(z.email('Escribe un correo válido, por ejemplo nombre@hotel.mx')),
    // Selects hold text: '' is «nothing chosen yet».
    role: z.string().min(1, 'Selecciona un rol').pipe(z.enum(ROLES, 'Selecciona un rol')),
    location_id: z.string(),
  })
  .check((context) => {
    if (context.value.role === 'housekeeping' && context.value.location_id === '') {
      context.issues.push({
        code: 'custom',
        path: ['location_id'],
        message: 'Selecciona la locación del personal de limpieza',
        input: context.value,
      })
    }
  })

export type UserFormValues = z.input<typeof userFormSchema>

export const EMPTY_USER_FORM_VALUES: UserFormValues = {
  full_name: '',
  email: '',
  role: '',
  location_id: '',
}

/** The values of a saved user, as the form holds them (selects hold text). */
export function userToFormValues(user: {
  full_name: string
  email: string
  role: HotelRole
  location: { id: number } | null
}): UserFormValues {
  return {
    full_name: user.full_name,
    email: user.email,
    role: user.role,
    location_id: user.location ? String(user.location.id) : '',
  }
}
