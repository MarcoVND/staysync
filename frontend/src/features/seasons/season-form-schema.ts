import { z } from 'zod'

import {
  checkedText,
  isNegativeNumber,
  moneyRule,
  WHOLE_NUMBER,
} from '../../shared/forms/field-rules'
import type { Season, SeasonInput, SeasonRate } from './seasons-api'

const MAX_NAME_LENGTH = 80
const MIN_PRIORITY = 0
const MAX_PRIORITY = 999

export const SEASON_FORM_FIELDS = ['name', 'start_date', 'end_date', 'priority'] as const

/** The field of the price of a room type (React Hook Form would read a numeric key as an array index). */
export function rateFieldName(roomTypeId: number): string {
  return `type_${roomTypeId}`
}

function priorityRule(value: string): string | undefined {
  const message = `La prioridad debe estar entre ${MIN_PRIORITY} y ${MAX_PRIORITY}`
  if (value === '') return 'Escribe la prioridad (0 si no importa)'
  if (isNegativeNumber(value)) return message
  if (!WHOLE_NUMBER.test(value)) return 'Usa un número entero'
  return Number(value) > MAX_PRIORITY ? message : undefined
}

/**
 * One schema for «Nueva temporada» and «Editar temporada»; the API repeats the same rules. Numbers
 * are typed as text (inputs hold text) and converted by `seasonFormToInput`. A blank price means
 * «usa el precio base del tipo», so it is valid.
 */
export const seasonFormSchema = z
  .object({
    name: z
      .string()
      .trim()
      .min(1, 'Escribe el nombre de la temporada')
      .max(MAX_NAME_LENGTH, `El nombre no puede tener más de ${MAX_NAME_LENGTH} caracteres`),
    start_date: checkedText((value) => (value === '' ? 'Elige la fecha inicial' : undefined)),
    end_date: checkedText((value) => (value === '' ? 'Elige la fecha final' : undefined)),
    priority: checkedText(priorityRule),
    rates: z.record(z.string(), checkedText(moneyRule(null, 'El precio no puede ser negativo'))),
  })
  .check((context) => {
    const { start_date: start, end_date: end } = context.value
    if (start !== '' && end !== '' && end < start) {
      context.issues.push({
        code: 'custom',
        path: ['end_date'],
        message: 'La fecha final no puede ser anterior a la inicial',
        input: context.value,
      })
    }
  })

export type SeasonFormValues = z.input<typeof seasonFormSchema>

export function emptySeasonFormValues(activeRoomTypeIds: readonly number[]): SeasonFormValues {
  return {
    name: '',
    start_date: '',
    end_date: '',
    priority: '0',
    rates: Object.fromEntries(activeRoomTypeIds.map((id) => [rateFieldName(id), ''])),
  }
}

/** The values of a saved season, with one price field for each active room type (blank = base price). */
export function seasonToFormValues(
  season: Season,
  activeRoomTypeIds: readonly number[],
): SeasonFormValues {
  const priceOf = (roomTypeId: number) =>
    season.rates.find((rate) => rate.room_type_id === roomTypeId)?.price_per_night ?? ''
  return {
    name: season.name,
    start_date: season.start_date,
    end_date: season.end_date,
    priority: String(season.priority),
    rates: Object.fromEntries(activeRoomTypeIds.map((id) => [rateFieldName(id), priceOf(id)])),
  }
}

/**
 * Validated form values to what the API takes. `keptRates` are the prices of room types that are no
 * longer active: the form does not show them, but saving must not erase them.
 */
export function seasonFormToInput(
  values: SeasonFormValues,
  activeRoomTypeIds: readonly number[],
  keptRates: readonly SeasonRate[] = [],
): SeasonInput {
  const typedRates = activeRoomTypeIds.flatMap((id) => {
    const price = (values.rates[rateFieldName(id)] ?? '').trim()
    return price === '' ? [] : [{ room_type_id: id, price_per_night: price }]
  })
  return {
    name: values.name.trim(),
    start_date: values.start_date,
    end_date: values.end_date,
    priority: Number(values.priority),
    rates: [...typedRates, ...keptRates],
  }
}
