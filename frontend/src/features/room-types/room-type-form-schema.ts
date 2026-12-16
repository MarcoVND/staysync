import { z } from 'zod'

import {
  checkedText,
  isNegativeNumber,
  moneyRule,
  WHOLE_NUMBER,
} from '../../shared/forms/field-rules'
import type { RoomCategory, RoomTypeInput } from './room-types-api'

const MAX_NAME_LENGTH = 80
const MAX_DESCRIPTION_LENGTH = 1000
const MIN_INCLUDED_CAPACITY = 1
const MAX_CAPACITY = 99

const CATEGORIES = ['room', 'apartment'] as const satisfies readonly RoomCategory[]

export const ROOM_TYPE_FORM_FIELDS = [
  'name',
  'category',
  'description',
  'included_capacity',
  'max_capacity',
  'base_price',
  'extra_person_price',
] as const

function includedCapacityRule(value: string): string | undefined {
  if (value === '') return 'Escribe la capacidad incluida'
  if (isNegativeNumber(value)) return `La capacidad incluida debe ser al menos ${MIN_INCLUDED_CAPACITY}`
  if (!WHOLE_NUMBER.test(value)) return 'Usa un número entero'
  const capacity = Number(value)
  if (capacity < MIN_INCLUDED_CAPACITY) {
    return `La capacidad incluida debe ser al menos ${MIN_INCLUDED_CAPACITY}`
  }
  if (capacity > MAX_CAPACITY) return `La capacidad no puede ser mayor que ${MAX_CAPACITY}`
  return undefined
}

function maxCapacityRule(value: string): string | undefined {
  if (value === '') return 'Escribe la capacidad máxima'
  if (isNegativeNumber(value) || !WHOLE_NUMBER.test(value)) return 'Usa un número entero'
  if (Number(value) > MAX_CAPACITY) return `La capacidad no puede ser mayor que ${MAX_CAPACITY}`
  return undefined
}

/**
 * One schema for «Nuevo tipo» and «Editar tipo»; the API repeats the same rules. Numbers are typed
 * as text (inputs hold text) and converted by `roomTypeFormToInput`.
 */
export const roomTypeFormSchema = z
  .object({
    name: z
      .string()
      .trim()
      .min(1, 'Escribe el nombre del tipo de habitación')
      .max(MAX_NAME_LENGTH, `El nombre no puede tener más de ${MAX_NAME_LENGTH} caracteres`),
    category: z.string().pipe(z.enum(CATEGORIES, 'Selecciona la categoría')),
    description: z
      .string()
      .trim()
      .max(
        MAX_DESCRIPTION_LENGTH,
        `La descripción no puede tener más de ${MAX_DESCRIPTION_LENGTH} caracteres`,
      ),
    included_capacity: checkedText(includedCapacityRule),
    max_capacity: checkedText(maxCapacityRule),
    base_price: checkedText(moneyRule('Escribe el precio base', 'El precio base no puede ser negativo')),
    extra_person_price: checkedText(
      moneyRule('Escribe el costo por persona extra', 'El costo por persona extra no puede ser negativo'),
    ),
  })
  .check((context) => {
    const { included_capacity: included, max_capacity: max } = context.value
    if (includedCapacityRule(included) !== undefined || maxCapacityRule(max) !== undefined) return
    if (Number(max) < Number(included)) {
      context.issues.push({
        code: 'custom',
        path: ['max_capacity'],
        message: 'La capacidad máxima no puede ser menor que la incluida',
        input: context.value,
      })
    }
  })

export type RoomTypeFormValues = z.input<typeof roomTypeFormSchema>

export const EMPTY_ROOM_TYPE_FORM_VALUES: RoomTypeFormValues = {
  name: '',
  category: 'room',
  description: '',
  included_capacity: '',
  max_capacity: '',
  base_price: '',
  extra_person_price: '0',
}

/** The values of a saved room type, as the form holds them (inputs hold text). */
export function roomTypeToFormValues(roomType: {
  name: string
  category: RoomCategory
  description: string | null
  included_capacity: number
  max_capacity: number
  base_price: string
  extra_person_price: string
}): RoomTypeFormValues {
  return {
    name: roomType.name,
    category: roomType.category,
    description: roomType.description ?? '',
    included_capacity: String(roomType.included_capacity),
    max_capacity: String(roomType.max_capacity),
    base_price: roomType.base_price,
    extra_person_price: roomType.extra_person_price,
  }
}

/** Validated form values to what the API takes: numbers as numbers, prices as decimal strings. */
export function roomTypeFormToInput(values: RoomTypeFormValues): RoomTypeInput {
  const description = values.description.trim()
  return {
    name: values.name.trim(),
    category: values.category as RoomCategory,
    description: description === '' ? null : description,
    included_capacity: Number(values.included_capacity),
    max_capacity: Number(values.max_capacity),
    base_price: values.base_price.trim(),
    extra_person_price: values.extra_person_price.trim(),
  }
}
