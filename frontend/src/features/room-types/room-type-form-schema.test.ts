import { describe, expect, it } from 'vitest'

import {
  EMPTY_ROOM_TYPE_FORM_VALUES,
  roomTypeFormSchema,
  roomTypeFormToInput,
  roomTypeToFormValues,
  type RoomTypeFormValues,
} from './room-type-form-schema'

const VALID: RoomTypeFormValues = {
  name: 'Doble',
  category: 'room',
  description: '',
  included_capacity: '2',
  max_capacity: '4',
  base_price: '850',
  extra_person_price: '150.50',
}

function messagesOf(overrides: Partial<RoomTypeFormValues>): Record<string, string> {
  const result = roomTypeFormSchema.safeParse({ ...VALID, ...overrides })
  if (result.success) return {}
  return Object.fromEntries(
    result.error.issues.map((issue) => [String(issue.path[0]), issue.message]),
  )
}

describe('roomTypeFormSchema', () => {
  it('accepts a valid type', () => {
    expect(messagesOf({})).toEqual({})
  })

  it('requires the name, the capacities and the prices, with messages in Spanish', () => {
    expect(
      messagesOf({
        name: '  ',
        included_capacity: '',
        max_capacity: '',
        base_price: '',
        extra_person_price: '',
      }),
    ).toEqual({
      name: 'Escribe el nombre del tipo de habitación',
      included_capacity: 'Escribe la capacidad incluida',
      max_capacity: 'Escribe la capacidad máxima',
      base_price: 'Escribe el precio base',
      extra_person_price: 'Escribe el costo por persona extra',
    })
  })

  it('does not let the maximum capacity be lower than the included one', () => {
    expect(messagesOf({ included_capacity: '3', max_capacity: '2' })).toEqual({
      max_capacity: 'La capacidad máxima no puede ser menor que la incluida',
    })
    expect(messagesOf({ included_capacity: '2', max_capacity: '2' })).toEqual({})
  })

  it('requires an included capacity of at least 1 and whole numbers up to 99', () => {
    expect(messagesOf({ included_capacity: '0' }).included_capacity).toBe(
      'La capacidad incluida debe ser al menos 1',
    )
    expect(messagesOf({ included_capacity: '-2' }).included_capacity).toBe(
      'La capacidad incluida debe ser al menos 1',
    )
    expect(messagesOf({ included_capacity: '1.5' }).included_capacity).toBe('Usa un número entero')
    expect(messagesOf({ max_capacity: 'x' }).max_capacity).toBe('Usa un número entero')
    expect(messagesOf({ max_capacity: '100' }).max_capacity).toBe(
      'La capacidad no puede ser mayor que 99',
    )
  })

  it('does not accept negative prices, more than two decimals or text', () => {
    expect(messagesOf({ base_price: '-1' }).base_price).toBe('El precio base no puede ser negativo')
    expect(messagesOf({ extra_person_price: '-0.5' }).extra_person_price).toBe(
      'El costo por persona extra no puede ser negativo',
    )
    expect(messagesOf({ base_price: '10.999' }).base_price).toBe('Usa máximo 2 decimales')
    expect(messagesOf({ base_price: 'mucho' }).base_price).toBe(
      'Escribe un monto, por ejemplo 850 o 850.50',
    )
    expect(messagesOf({ base_price: '100000000' }).base_price).toBe('El monto es demasiado grande')
  })

  it('accepts free prices', () => {
    expect(messagesOf({ base_price: '0', extra_person_price: '0.00' })).toEqual({})
  })

  it('limits the name to 80 characters and the description to 1000', () => {
    expect(messagesOf({ name: 'x'.repeat(81) }).name).toBe(
      'El nombre no puede tener más de 80 caracteres',
    )
    expect(messagesOf({ description: 'x'.repeat(1001) }).description).toBe(
      'La descripción no puede tener más de 1000 caracteres',
    )
  })

  it('only accepts the known categories', () => {
    expect(messagesOf({ category: 'villa' }).category).toBe('Selecciona la categoría')
    expect(messagesOf({ category: 'apartment' })).toEqual({})
  })

  it('starts with a room category and no extra person cost', () => {
    expect(EMPTY_ROOM_TYPE_FORM_VALUES.category).toBe('room')
    expect(EMPTY_ROOM_TYPE_FORM_VALUES.extra_person_price).toBe('0')
  })
})

describe('form values and API input', () => {
  it('converts the text of the form to what the API takes, prices staying decimal strings', () => {
    expect(
      roomTypeFormToInput({ ...VALID, name: ' Doble ', description: '  Vista al mar ' }),
    ).toEqual({
      name: 'Doble',
      category: 'room',
      description: 'Vista al mar',
      included_capacity: 2,
      max_capacity: 4,
      base_price: '850',
      extra_person_price: '150.50',
    })
  })

  it('sends a blank description as null so it clears the saved one', () => {
    expect(roomTypeFormToInput({ ...VALID, description: '   ' }).description).toBeNull()
  })

  it('turns a saved room type into the values of the form', () => {
    expect(
      roomTypeToFormValues({
        name: 'Suite',
        category: 'apartment',
        description: null,
        included_capacity: 3,
        max_capacity: 6,
        base_price: '1200.00',
        extra_person_price: '0.00',
      }),
    ).toEqual({
      name: 'Suite',
      category: 'apartment',
      description: '',
      included_capacity: '3',
      max_capacity: '6',
      base_price: '1200.00',
      extra_person_price: '0.00',
    })
  })
})
