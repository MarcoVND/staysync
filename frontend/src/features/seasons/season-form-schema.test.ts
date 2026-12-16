import { describe, expect, it } from 'vitest'

import {
  emptySeasonFormValues,
  rateFieldName,
  seasonFormSchema,
  seasonFormToInput,
  seasonToFormValues,
  type SeasonFormValues,
} from './season-form-schema'
import { seasonSummary } from './seasons-test-helpers'

const VALID: SeasonFormValues = {
  name: 'Semana Santa',
  start_date: '2026-03-29',
  end_date: '2026-04-05',
  priority: '5',
  rates: { [rateFieldName(1)]: '1200', [rateFieldName(2)]: '' },
}

function messagesOf(overrides: Partial<SeasonFormValues>): Record<string, string> {
  const result = seasonFormSchema.safeParse({ ...VALID, ...overrides })
  if (result.success) return {}
  return Object.fromEntries(
    result.error.issues.map((issue) => [issue.path.join('.'), issue.message]),
  )
}

describe('seasonFormSchema', () => {
  it('accepts a valid season, with blank prices', () => {
    expect(messagesOf({})).toEqual({})
  })

  it('requires the name and both dates, with messages in Spanish', () => {
    expect(messagesOf({ name: '  ', start_date: '', end_date: '', priority: '' })).toEqual({
      name: 'Escribe el nombre de la temporada',
      start_date: 'Elige la fecha inicial',
      end_date: 'Elige la fecha final',
      priority: 'Escribe la prioridad (0 si no importa)',
    })
  })

  it('does not accept a name longer than 80 characters', () => {
    expect(messagesOf({ name: 'x'.repeat(81) }).name).toBe(
      'El nombre no puede tener más de 80 caracteres',
    )
  })

  it('does not let the end date be before the start date, but accepts a one day season', () => {
    expect(messagesOf({ start_date: '2026-04-05', end_date: '2026-03-29' })).toEqual({
      end_date: 'La fecha final no puede ser anterior a la inicial',
    })
    expect(messagesOf({ start_date: '2026-04-05', end_date: '2026-04-05' })).toEqual({})
  })

  it('requires a whole priority between 0 and 999', () => {
    expect(messagesOf({ priority: '-1' }).priority).toBe('La prioridad debe estar entre 0 y 999')
    expect(messagesOf({ priority: '1000' }).priority).toBe('La prioridad debe estar entre 0 y 999')
    expect(messagesOf({ priority: '2.5' }).priority).toBe('Usa un número entero')
    expect(messagesOf({ priority: '999' })).toEqual({})
  })

  it('does not accept negative prices, more than two decimals or text', () => {
    const rate = `rates.${rateFieldName(1)}`
    expect(messagesOf({ rates: { [rateFieldName(1)]: '-1' } })[rate]).toBe(
      'El precio no puede ser negativo',
    )
    expect(messagesOf({ rates: { [rateFieldName(1)]: '10.999' } })[rate]).toBe(
      'Usa máximo 2 decimales',
    )
    expect(messagesOf({ rates: { [rateFieldName(1)]: 'mucho' } })[rate]).toBe(
      'Escribe un monto, por ejemplo 850 o 850.50',
    )
    expect(messagesOf({ rates: { [rateFieldName(1)]: '0' } })).toEqual({})
  })
})

describe('season form values', () => {
  it('starts empty with a priority of 0 and a blank price for each active type', () => {
    expect(emptySeasonFormValues([1, 2])).toEqual({
      name: '',
      start_date: '',
      end_date: '',
      priority: '0',
      rates: { type_1: '', type_2: '' },
    })
  })

  it('fills the prices a season has and leaves the rest blank', () => {
    const season = seasonSummary({ rates: [{ room_type_id: 2, price_per_night: '1800.00' }] })

    expect(seasonToFormValues(season, [1, 2]).rates).toEqual({ type_1: '', type_2: '1800.00' })
  })

  it('sends the typed prices as decimal strings, skips the blank ones and keeps the hidden ones', () => {
    const input = seasonFormToInput(
      { ...VALID, name: '  Semana Santa ', rates: { type_1: ' 1200 ', type_2: '' } },
      [1, 2],
      [{ room_type_id: 3, price_per_night: '700.00' }],
    )

    expect(input).toEqual({
      name: 'Semana Santa',
      start_date: '2026-03-29',
      end_date: '2026-04-05',
      priority: 5,
      rates: [
        { room_type_id: 1, price_per_night: '1200' },
        { room_type_id: 3, price_per_night: '700.00' },
      ],
    })
  })
})
