import { describe, expect, it } from 'vitest'

import { cashDifference, differenceKind, toCents } from './cash-difference'

describe('cashDifference', () => {
  it.each([
    ['900', '900.00', 0],
    ['950.50', '900.00', 50.5],
    ['899.99', '900.00', -0.01],
    ['0.30', '0.10', 0.2],
  ])('counted %s against expected %s is %s', (counted, expected, difference) => {
    expect(cashDifference(counted, expected)).toBe(difference)
  })

  it.each(['', 'abc', '-5', '10.999', '1e3'])('has no difference while «%s» is not an amount', (counted) => {
    expect(cashDifference(counted, '900.00')).toBeNull()
  })

  it('reads amounts as whole cents', () => {
    expect(toCents('850.5')).toBe(85050)
    expect(toCents(' 12 ')).toBe(1200)
  })

  it('tells short, over and even', () => {
    expect(differenceKind(-0.01)).toBe('short')
    expect(differenceKind(5)).toBe('over')
    expect(differenceKind(0)).toBe('even')
  })
})
