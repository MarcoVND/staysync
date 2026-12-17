import { z } from 'zod'

import { checkedText, moneyRule } from '../../shared/forms/field-rules'
import type { OpenShiftInput } from './cash-api'

export const OPEN_SHIFT_FORM_FIELDS = ['location_id', 'opening_float'] as const

export const openShiftFormSchema = z.object({
  location_id: z.string().min(1, 'Elige la locación del turno'),
  opening_float: checkedText(
    moneyRule('Escribe el fondo inicial', 'El fondo inicial no puede ser negativo'),
  ),
})

export type OpenShiftFormValues = z.input<typeof openShiftFormSchema>

export function openShiftFormToInput(values: OpenShiftFormValues): OpenShiftInput {
  return { location_id: Number(values.location_id), opening_float: values.opening_float.trim() }
}
