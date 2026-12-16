import { describe, expect, it } from 'vitest'

import { formatMxn } from './currency'

describe('formatMxn', () => {
  it('formats pesos with the dollar sign, thousands separators and two decimals', () => {
    expect(formatMxn(1250.5)).toBe('$1,250.50')
    expect(formatMxn(0)).toBe('$0.00')
  })

  it('accepts decimal strings from the API', () => {
    expect(formatMxn('3499.9')).toBe('$3,499.90')
  })

  it('formats negative amounts', () => {
    expect(formatMxn(-80)).toBe('-$80.00')
  })

  it('rejects values that are not numbers', () => {
    expect(() => formatMxn('abc')).toThrow(RangeError)
  })
})
