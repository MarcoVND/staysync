import { z } from 'zod'

export const MAX_TEXT_LENGTH = 1000
export const TOO_LONG_MESSAGE = `Escribe como máximo ${String(MAX_TEXT_LENGTH)} caracteres.`

/** The same rules as the API. */
export const failureFormSchema = z.object({
  room_id: z.string().min(1, 'Elige la habitación.'),
  description: z.string().trim().min(1, 'Describe la falla.').max(MAX_TEXT_LENGTH, TOO_LONG_MESSAGE),
  blocks_room: z.boolean(),
})

export type FailureFormValues = z.infer<typeof failureFormSchema>
