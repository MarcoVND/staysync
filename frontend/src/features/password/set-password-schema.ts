import { z } from 'zod'

import { MIN_PASSWORD_LENGTH } from './password-strength'

export const MISMATCH_MESSAGE = 'Las contraseñas no coinciden'
export const TOO_SHORT_MESSAGE = `La contraseña debe tener al menos ${MIN_PASSWORD_LENGTH} caracteres`

export const setPasswordSchema = z
  .object({
    // Not trimmed: spaces may be part of the password.
    password: z.string().min(MIN_PASSWORD_LENGTH, TOO_SHORT_MESSAGE),
    confirmation: z.string().min(1, 'Escribe la contraseña otra vez'),
  })
  .check((context) => {
    if (context.value.confirmation !== '' && context.value.confirmation !== context.value.password) {
      context.issues.push({
        code: 'custom',
        path: ['confirmation'],
        message: MISMATCH_MESSAGE,
        input: context.value,
      })
    }
  })

export type SetPasswordFormValues = z.input<typeof setPasswordSchema>
