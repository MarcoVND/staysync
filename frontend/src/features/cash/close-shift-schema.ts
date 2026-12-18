import { z } from 'zod'

import { checkedText, moneyRule } from '../../shared/forms/field-rules'
import type { CloseShiftInput } from './cash-api'

export const CLOSE_SHIFT_FORM_FIELDS = ['counted_cash', 'notes'] as const
export const MAX_NOTES_LENGTH = 500

export const closeShiftFormSchema = z.object({
  counted_cash: checkedText(
    moneyRule('Escribe el efectivo contado', 'El efectivo contado no puede ser negativo'),
  ),
  notes: z.string().trim().max(MAX_NOTES_LENGTH, `Máximo ${String(MAX_NOTES_LENGTH)} caracteres`),
})

export type CloseShiftFormValues = z.input<typeof closeShiftFormSchema>

export function closeShiftFormToInput(values: CloseShiftFormValues): CloseShiftInput {
  const notes = values.notes.trim()
  return notes ? { counted_cash: values.counted_cash.trim(), notes } : { counted_cash: values.counted_cash.trim() }
}
