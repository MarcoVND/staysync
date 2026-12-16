import { describe, expect, it } from 'vitest'

import {
  EMPTY_GUEST_FORM_VALUES,
  formValuesToGuestInput,
  guestFormSchema,
  isGuestFormEmpty,
} from './guest-form-schema'

const VALID = { ...EMPTY_GUEST_FORM_VALUES, full_name: ' Ana Ruiz ', phone: ' 55 1234 5678 ' }

describe('guestFormSchema', () => {
  it('accepts a guest without email, origin or notes', () => {
    expect(guestFormSchema.safeParse(VALID).success).toBe(true)
  })

  it.each([
    [{ full_name: '  ' }, 'Escribe el nombre del huésped'],
    [{ phone: '' }, 'Escribe el teléfono del huésped'],
    [{ phone: '12345' }, 'El teléfono debe tener al menos 7 dígitos'],
    [{ phone: 'abc1234567' }, 'El teléfono debe tener al menos 7 dígitos'],
    [{ email: 'sin-arroba' }, 'Escribe un correo válido'],
  ])('rejects %j', (changes, message) => {
    const result = guestFormSchema.safeParse({ ...VALID, ...changes })

    expect(result.success).toBe(false)
    expect(result.error?.issues.map((issue) => issue.message)).toContain(message)
  })
})

describe('formValuesToGuestInput', () => {
  it('trims and turns the empty optional fields into null', () => {
    expect(formValuesToGuestInput({ ...VALID, origin: '  Puebla ' })).toEqual({
      full_name: 'Ana Ruiz',
      phone: '55 1234 5678',
      email: null,
      origin: 'Puebla',
      notes: null,
    })
  })

  it('knows when nothing has been typed', () => {
    expect(isGuestFormEmpty(EMPTY_GUEST_FORM_VALUES)).toBe(true)
    expect(isGuestFormEmpty({ ...EMPTY_GUEST_FORM_VALUES, notes: 'x' })).toBe(false)
  })
})
