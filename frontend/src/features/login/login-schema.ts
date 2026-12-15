import { z } from 'zod'

export const loginSchema = z.object({
  email: z
    .string()
    .trim()
    .min(1, 'Escribe tu correo electrónico')
    .pipe(z.email('Escribe un correo válido, por ejemplo nombre@hotel.mx')),
  // Not trimmed: spaces may be part of the password.
  password: z.string().min(1, 'Escribe tu contraseña'),
})

export type LoginFormValues = z.input<typeof loginSchema>
