import { z } from 'zod'

import { checkedText, moneyRule } from '../../shared/forms/field-rules'
import type { ExtraCharge, ExtraChargeInput } from './extra-charges-api'

const MAX_NAME_LENGTH = 80

export const EXTRA_CHARGE_FORM_FIELDS = ['name', 'suggested_amount'] as const

/** One schema for «Nuevo cargo» and «Editar cargo»; the API repeats the same rules. */
export const extraChargeFormSchema = z.object({
  name: z
    .string()
    .trim()
    .min(1, 'Escribe el nombre del cargo')
    .max(MAX_NAME_LENGTH, `El nombre no puede tener más de ${MAX_NAME_LENGTH} caracteres`),
  suggested_amount: checkedText(
    moneyRule('Escribe el monto sugerido', 'El monto sugerido no puede ser negativo'),
  ),
})

export type ExtraChargeFormValues = z.input<typeof extraChargeFormSchema>

export const EMPTY_EXTRA_CHARGE_FORM_VALUES: ExtraChargeFormValues = {
  name: '',
  suggested_amount: '0',
}

export function extraChargeToFormValues(
  charge: Pick<ExtraCharge, 'name' | 'suggested_amount'>,
): ExtraChargeFormValues {
  return { name: charge.name, suggested_amount: charge.suggested_amount }
}

export function extraChargeFormToInput(values: ExtraChargeFormValues): ExtraChargeInput {
  return { name: values.name.trim(), suggested_amount: values.suggested_amount.trim() }
}
