import { describe, expect, it } from 'vitest'

import {
  lineChangeCents,
  lineToInput,
  newLineDraft,
  toCents,
  totalChangeCents,
  totalCents,
  totalError,
  validateLine,
  type PaymentLineDraft,
} from './payment-lines'

function line(changes: Partial<PaymentLineDraft>): PaymentLineDraft {
  return { ...newLineDraft(1), ...changes }
}

describe('toCents', () => {
  it.each([
    ['100', 10000],
    ['100.5', 10050],
    ['0.07', 7],
    [' 12.34 ', 1234],
  ])('reads %s', (text, cents) => {
    expect(toCents(text)).toBe(cents)
  })

  it.each(['', 'abc', '-5', '1.234', '1,5'])('refuses %j', (text) => {
    expect(toCents(text)).toBeNull()
  })
})

describe('change', () => {
  it('is the cash received beyond the amount, to the cent', () => {
    expect(lineChangeCents(line({ amount: '350.10', received: '500' }))).toBe(14990)
  })

  it('is zero without received, with less than the amount, or outside cash', () => {
    expect(lineChangeCents(line({ amount: '100' }))).toBe(0)
    expect(lineChangeCents(line({ amount: '100', received: '50' }))).toBe(0)
    expect(lineChangeCents(line({ method: 'transfer', amount: '100', received: '500' }))).toBe(0)
  })

  it('adds up across lines', () => {
    const lines = [
      line({ key: 1, amount: '100', received: '120' }),
      line({ key: 2, amount: '50', received: '100' }),
      line({ key: 3, method: 'card_terminal', amount: '25', reference: 'T1' }),
    ]
    expect(totalCents(lines)).toBe(17500)
    expect(totalChangeCents(lines)).toBe(7000)
  })
})

describe('validateLine', () => {
  it('accepts a cash line with or without received', () => {
    expect(validateLine(line({ amount: '100' }))).toEqual({})
    expect(validateLine(line({ amount: '100', received: '100' }))).toEqual({})
  })

  it('asks for a positive amount with at most two decimals', () => {
    expect(validateLine(line({ amount: '' })).amount).toBe('Escribe el monto')
    expect(validateLine(line({ amount: '0' })).amount).toBe('El monto debe ser mayor a 0')
    expect(validateLine(line({ amount: '1.234' })).amount).toBe('Usa máximo 2 decimales')
  })

  it('refuses cash received below the amount', () => {
    expect(validateLine(line({ amount: '100', received: '99.99' })).received).toBe(
      'Lo recibido no puede ser menor al monto',
    )
  })

  it.each(['transfer', 'card_terminal'] as const)('requires a reference for %s', (method) => {
    expect(validateLine(line({ method, amount: '10', reference: '  ' })).reference).toBe(
      'Captura la referencia',
    )
    expect(validateLine(line({ method, amount: '10', reference: 'SPEI-1' }))).toEqual({})
  })
})

describe('totalError', () => {
  it('needs something to charge and stops at the balance', () => {
    expect(totalError(0, 50000)).toBe('Captura al menos un monto')
    expect(totalError(50001, 50000)).toBe(
      'El total no puede rebasar el saldo pendiente de $500.00',
    )
    expect(totalError(50000, 50000)).toBeNull()
    expect(totalError(999999, null)).toBeNull()
  })
})

describe('lineToInput', () => {
  it('sends received only for cash and the reference only for the other methods', () => {
    expect(lineToInput(line({ amount: ' 100 ', received: '150' }))).toEqual({
      method: 'cash',
      amount: '100',
      amount_received: '150',
    })
    expect(lineToInput(line({ amount: '100', reference: 'ignored' }))).toEqual({
      method: 'cash',
      amount: '100',
    })
    expect(lineToInput(line({ method: 'transfer', amount: '5', reference: ' A1 ' }))).toEqual({
      method: 'transfer',
      amount: '5',
      reference: 'A1',
    })
  })
})
