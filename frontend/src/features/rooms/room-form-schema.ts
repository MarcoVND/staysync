import { z } from 'zod'

import type { RoomInput } from './rooms-api'

const MAX_CODE_LENGTH = 30
const MAX_NOTES_LENGTH = 1000

export const ROOM_FORM_FIELDS = ['code', 'location_id', 'room_type_id', 'notes'] as const

/**
 * One schema for «Nueva habitación» and «Editar habitación»; the API repeats the same rules. The
 * selects hold text (the id of the option), converted by `roomFormToInput`.
 */
export const roomFormSchema = z.object({
  code: z
    .string()
    .trim()
    .min(1, 'Escribe el número o nombre de la habitación')
    .max(MAX_CODE_LENGTH, `El número o nombre no puede tener más de ${MAX_CODE_LENGTH} caracteres`),
  location_id: z.string().min(1, 'Selecciona la locación'),
  room_type_id: z.string().min(1, 'Selecciona el tipo de habitación'),
  notes: z
    .string()
    .trim()
    .max(MAX_NOTES_LENGTH, `Las notas no pueden tener más de ${MAX_NOTES_LENGTH} caracteres`),
})

export type RoomFormValues = z.input<typeof roomFormSchema>

export const EMPTY_ROOM_FORM_VALUES: RoomFormValues = {
  code: '',
  location_id: '',
  room_type_id: '',
  notes: '',
}

/** The values of a saved room, as the form holds them (inputs hold text). */
export function roomToFormValues(room: {
  code: string
  location: { id: number }
  room_type: { id: number }
  notes: string | null
}): RoomFormValues {
  return {
    code: room.code,
    location_id: String(room.location.id),
    room_type_id: String(room.room_type.id),
    notes: room.notes ?? '',
  }
}

/** Validated form values to what the API takes. */
export function roomFormToInput(values: RoomFormValues): RoomInput {
  const notes = values.notes.trim()
  return {
    code: values.code.trim(),
    location_id: Number(values.location_id),
    room_type_id: Number(values.room_type_id),
    notes: notes === '' ? null : notes,
  }
}
