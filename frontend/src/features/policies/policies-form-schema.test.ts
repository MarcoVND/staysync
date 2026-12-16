import { describe, expect, it } from 'vitest'

import {
  policiesFormSchema,
  policiesFormToInput,
  policiesToFormValues,
  type PoliciesFormValues,
} from './policies-form-schema'
import { policiesSummary } from './policies-test-helpers'

const VALID: PoliciesFormValues = {
  deposit_percentage: '50',
  hold_hours: '24',
  reschedule_validity_value: '3',
  reschedule_validity_unit: 'month',
  check_in_time: '15:00',
  check_out_time: '12:00',
  timezone: 'America/Mexico_City',
}

function messagesOf(overrides: Partial<PoliciesFormValues>): Record<string, string> {
  const result = policiesFormSchema.safeParse({ ...VALID, ...overrides })
  if (result.success) return {}
  return Object.fromEntries(result.error.issues.map((issue) => [String(issue.path[0]), issue.message]))
}

describe('policiesFormSchema', () => {
  it('accepts valid policies', () => {
    expect(messagesOf({})).toEqual({})
  })

  it('requires every field, with messages in Spanish', () => {
    expect(
      messagesOf({
        deposit_percentage: '',
        hold_hours: '',
        reschedule_validity_value: '',
        check_in_time: '',
        check_out_time: '',
        timezone: '  ',
      }),
    ).toEqual({
      deposit_percentage: 'Escribe el porcentaje de anticipo',
      hold_hours: 'Escribe las horas de apartado',
      reschedule_validity_value: 'Escribe la vigencia del anticipo',
      check_in_time: 'Escribe la hora de check-in',
      check_out_time: 'Escribe la hora de check-out',
      timezone: 'Selecciona la zona horaria',
    })
  })

  it('accepts a deposit from 0 to 100 and nothing else', () => {
    for (const value of ['0', '100', '33.33', '99.5']) expect(messagesOf({ deposit_percentage: value })).toEqual({})
    for (const value of ['-1', '100.5', '101']) {
      expect(messagesOf({ deposit_percentage: value }).deposit_percentage).toBe(
        'El anticipo debe estar entre 0 y 100 por ciento',
      )
    }
    expect(messagesOf({ deposit_percentage: '10.123' }).deposit_percentage).toBe(
      'Usa máximo 2 decimales',
    )
    expect(messagesOf({ deposit_percentage: 'mucho' }).deposit_percentage).toBe(
      'Escribe un número, por ejemplo 50 o 33.5',
    )
  })

  it('requires hold hours above 0', () => {
    for (const value of ['0', '-3', '8761']) {
      expect(messagesOf({ hold_hours: value }).hold_hours).toBe(
        'El tiempo de apartado debe ser de 1 a 8760 horas',
      )
    }
    expect(messagesOf({ hold_hours: '1.5' }).hold_hours).toBe('Usa un número entero')
    expect(messagesOf({ hold_hours: '1' })).toEqual({})
  })

  it('requires a validity above 0 in days or months', () => {
    expect(messagesOf({ reschedule_validity_value: '0' }).reschedule_validity_value).toBe(
      'La vigencia debe ser de 1 a 999',
    )
    expect(messagesOf({ reschedule_validity_unit: 'year' }).reschedule_validity_unit).toBe(
      'Selecciona días o meses',
    )
    expect(messagesOf({ reschedule_validity_unit: 'day' })).toEqual({})
  })

  it('requires the times as HH:MM', () => {
    expect(messagesOf({ check_in_time: '25:00' }).check_in_time).toBe(
      'Escribe la hora con el formato 15:00',
    )
    expect(messagesOf({ check_out_time: '9am' }).check_out_time).toBe(
      'Escribe la hora con el formato 15:00',
    )
    expect(messagesOf({ check_in_time: '00:00', check_out_time: '23:59' })).toEqual({})
  })
})

describe('policies form values', () => {
  it('writes the saved policies as the inputs hold them', () => {
    expect(policiesToFormValues(policiesSummary({ check_in_time: '15:00:00' }))).toEqual(VALID)
  })

  it('sends the whole numbers as numbers and the percentage as a decimal string', () => {
    expect(policiesFormToInput({ ...VALID, deposit_percentage: ' 33.5 ', timezone: ' America/Cancun ' })).toEqual({
      deposit_percentage: '33.5',
      hold_hours: 24,
      reschedule_validity_value: 3,
      reschedule_validity_unit: 'month',
      check_in_time: '15:00',
      check_out_time: '12:00',
      timezone: 'America/Cancun',
    })
  })
})
