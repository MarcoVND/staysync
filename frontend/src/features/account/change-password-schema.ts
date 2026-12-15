import { z } from 'zod'

import { MIN_PASSWORD_LENGTH } from '../password/password-strength'
import { MISMATCH_MESSAGE, TOO_SHORT_MESSAGE } from '../password/set-password-schema'

export const CURRENT_REQUIRED_MESSAGE = 'Escribe tu contraseña actual'
export const SAME_AS_CURRENT_MESSAGE = 'La nueva contraseña debe ser distinta de la actual'

export const changePasswordSchema = z
  .object({
    // Not trimmed: spaces may be part of the password.
    currentPassword: z.string().min(1, CURRENT_REQUIRED_MESSAGE),
    newPassword: z.string().min(MIN_PASSWORD_LENGTH, TOO_SHORT_MESSAGE),
    confirmation: z.string().min(1, 'Escribe la contraseña otra vez'),
  })
  .check((context) => {
    const { currentPassword, newPassword, confirmation } = context.value
    const addIssue = (field: string, message: string) => {
      context.issues.push({ code: 'custom', path: [field], message, input: context.value })
    }
    if (newPassword.length >= MIN_PASSWORD_LENGTH && newPassword === currentPassword) {
      addIssue('newPassword', SAME_AS_CURRENT_MESSAGE)
    }
    if (confirmation !== '' && confirmation !== newPassword) {
      addIssue('confirmation', MISMATCH_MESSAGE)
    }
  })

export type ChangePasswordFormValues = z.input<typeof changePasswordSchema>
