import { z } from 'zod'

import { WHOLE_NUMBER, checkedText } from '../../shared/forms/field-rules'
import type { Policies, PoliciesInput, ValidityUnit } from './policies-api'

const MAX_HOLD_HOURS = 8760
const MAX_VALIDITY = 999
const TIME = /^([01]\d|2[0-3]):[0-5]\d$/
const DECIMAL = /^\d+(\.\d+)?$/

export const POLICIES_FORM_FIELDS = [
  'deposit_percentage',
  'hold_hours',
  'reschedule_validity_value',
  'reschedule_validity_unit',
  'check_in_time',
  'check_out_time',
  'timezone',
] as const

const UNITS = ['day', 'month'] as const satisfies readonly ValidityUnit[]

function depositRule(value: string): string | undefined {
  const message = 'El anticipo debe estar entre 0 y 100 por ciento'
  if (value === '') return 'Escribe el porcentaje de anticipo'
  if (!DECIMAL.test(value)) return value.startsWith('-') ? message : 'Escribe un número, por ejemplo 50 o 33.5'
  if (/\.\d{3,}$/.test(value)) return 'Usa máximo 2 decimales'
  return Number(value) > 100 ? message : undefined
}

function positiveWholeRule(emptyMessage: string, maximum: number, rangeMessage: string) {
  return (value: string): string | undefined => {
    if (value === '') return emptyMessage
    if (!WHOLE_NUMBER.test(value)) return value.startsWith('-') ? rangeMessage : 'Usa un número entero'
    const number = Number(value)
    return number < 1 || number > maximum ? rangeMessage : undefined
  }
}

function timeRule(emptyMessage: string) {
  return (value: string): string | undefined => {
    if (value === '') return emptyMessage
    return TIME.test(value) ? undefined : 'Escribe la hora con el formato 15:00'
  }
}

/**
 * The schema of the policies form; the API repeats the same rules. Numbers are typed as text
 * (inputs hold text) and converted by `policiesFormToInput`. The time zone is chosen from the
 * picker, which only offers IANA names, so it only has to be present.
 */
export const policiesFormSchema = z.object({
  deposit_percentage: checkedText(depositRule),
  hold_hours: checkedText(
    positiveWholeRule(
      'Escribe las horas de apartado',
      MAX_HOLD_HOURS,
      `El tiempo de apartado debe ser de 1 a ${MAX_HOLD_HOURS} horas`,
    ),
  ),
  reschedule_validity_value: checkedText(
    positiveWholeRule(
      'Escribe la vigencia del anticipo',
      MAX_VALIDITY,
      `La vigencia debe ser de 1 a ${MAX_VALIDITY}`,
    ),
  ),
  reschedule_validity_unit: z.string().pipe(z.enum(UNITS, 'Selecciona días o meses')),
  check_in_time: checkedText(timeRule('Escribe la hora de check-in')),
  check_out_time: checkedText(timeRule('Escribe la hora de check-out')),
  timezone: z.string().trim().min(1, 'Selecciona la zona horaria'),
})

export type PoliciesFormValues = z.input<typeof policiesFormSchema>

/** The values of the saved policies, as the form holds them (inputs hold text). */
export function policiesToFormValues(policies: Policies): PoliciesFormValues {
  return {
    deposit_percentage: policies.deposit_percentage.replace(/\.00$/, ''),
    hold_hours: String(policies.hold_hours),
    reschedule_validity_value: String(policies.reschedule_validity_value),
    reschedule_validity_unit: policies.reschedule_validity_unit,
    check_in_time: policies.check_in_time.slice(0, 5),
    check_out_time: policies.check_out_time.slice(0, 5),
    timezone: policies.timezone,
  }
}

/** Validated form values to what the API takes: whole numbers as numbers, the percentage as a decimal string. */
export function policiesFormToInput(values: PoliciesFormValues): PoliciesInput {
  return {
    deposit_percentage: values.deposit_percentage.trim(),
    hold_hours: Number(values.hold_hours),
    reschedule_validity_value: Number(values.reschedule_validity_value),
    reschedule_validity_unit: values.reschedule_validity_unit as ValidityUnit,
    check_in_time: values.check_in_time,
    check_out_time: values.check_out_time,
    timezone: values.timezone.trim(),
  }
}
