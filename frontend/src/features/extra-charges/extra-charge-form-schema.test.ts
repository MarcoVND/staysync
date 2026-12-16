import { describe, expect, it } from 'vitest'

import {
  extraChargeFormSchema,
  extraChargeFormToInput,
  extraChargeToFormValues,
  type ExtraChargeFormValues,
} from './extra-charge-form-schema'

const VALID: ExtraChargeFormValues = { name: 'Desayuno', suggested_amount: '80' }

function messagesOf(overrides: Partial<ExtraChargeFormValues>): Record<string, string> {
  const result = extraChargeFormSchema.safeParse({ ...VALID, ...overrides })
  if (result.success) return {}
  return Object.fromEntries(result.error.issues.map((issue) => [String(issue.path[0]), issue.message]))
}

describe('extraChargeFormSchema', () => {
  it('accepts a valid charge, free ones included', () => {
    expect(messagesOf({})).toEqual({})
    expect(messagesOf({ suggested_amount: '0' })).toEqual({})
  })

  it('requires the name and the amount, with messages in Spanish', () => {
    expect(messagesOf({ name: '  ', suggested_amount: '' })).toEqual({
      name: 'Escribe el nombre del cargo',
      suggested_amount: 'Escribe el monto sugerido',
    })
  })

  it('does not accept a name longer than 80 characters', () => {
    expect(messagesOf({ name: 'x'.repeat(81) }).name).toBe(
      'El nombre no puede tener más de 80 caracteres',
    )
  })

  it('does not accept a negative amount, more than two decimals or text', () => {
    expect(messagesOf({ suggested_amount: '-1' }).suggested_amount).toBe(
      'El monto sugerido no puede ser negativo',
    )
    expect(messagesOf({ suggested_amount: '1.999' }).suggested_amount).toBe('Usa máximo 2 decimales')
    expect(messagesOf({ suggested_amount: 'mucho' }).suggested_amount).toBe(
      'Escribe un monto, por ejemplo 850 o 850.50',
    )
  })

  it('writes the saved charge in the form and sends the amount as a decimal string', () => {
    expect(extraChargeToFormValues({ name: 'Mascota', suggested_amount: '100.00' })).toEqual({
      name: 'Mascota',
      suggested_amount: '100.00',
    })
    expect(extraChargeFormToInput({ name: ' Desayuno ', suggested_amount: ' 80.5 ' })).toEqual({
      name: 'Desayuno',
      suggested_amount: '80.5',
    })
  })
})
