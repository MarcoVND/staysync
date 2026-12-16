import { describe, expect, it } from 'vitest'

import {
  EMPTY_ROOM_FORM_VALUES,
  roomFormSchema,
  roomFormToInput,
  roomToFormValues,
  type RoomFormValues,
} from './room-form-schema'

const VALID: RoomFormValues = {
  code: '101',
  location_id: '1',
  room_type_id: '2',
  notes: '',
}

function messagesOf(overrides: Partial<RoomFormValues>): Record<string, string> {
  const result = roomFormSchema.safeParse({ ...VALID, ...overrides })
  if (result.success) return {}
  return Object.fromEntries(
    result.error.issues.map((issue) => [String(issue.path[0]), issue.message]),
  )
}

describe('roomFormSchema', () => {
  it('accepts a valid room', () => {
    expect(messagesOf({})).toEqual({})
  })

  it('asks for the code, the location and the type', () => {
    expect(messagesOf(EMPTY_ROOM_FORM_VALUES)).toEqual({
      code: 'Escribe el número o nombre de la habitación',
      location_id: 'Selecciona la locación',
      room_type_id: 'Selecciona el tipo de habitación',
    })
  })

  it('treats a blank code as missing and limits it to 30 characters', () => {
    expect(messagesOf({ code: '   ' }).code).toBe('Escribe el número o nombre de la habitación')
    expect(messagesOf({ code: 'x'.repeat(30) })).toEqual({})
    expect(messagesOf({ code: 'x'.repeat(31) }).code).toBe(
      'El número o nombre no puede tener más de 30 caracteres',
    )
  })

  it('limits the notes to 1000 characters', () => {
    expect(messagesOf({ notes: 'n'.repeat(1000) })).toEqual({})
    expect(messagesOf({ notes: 'n'.repeat(1001) }).notes).toBe(
      'Las notas no pueden tener más de 1000 caracteres',
    )
  })

  it('turns the values into what the API takes: ids as numbers, blank notes as null', () => {
    expect(roomFormToInput({ ...VALID, code: '  101A ', notes: '  ' })).toEqual({
      code: '101A',
      location_id: 1,
      room_type_id: 2,
      notes: null,
    })
    expect(roomFormToInput({ ...VALID, notes: ' Vista ' }).notes).toBe('Vista')
  })

  it('fills the form with the values of a saved room', () => {
    expect(
      roomToFormValues({
        code: 'Suite 1',
        location: { id: 3 },
        room_type: { id: 4 },
        notes: null,
      }),
    ).toEqual({ code: 'Suite 1', location_id: '3', room_type_id: '4', notes: '' })
  })
})
