import { describe, expect, it } from 'vitest'

import { evaluatePassword, MIN_PASSWORD_LENGTH } from './password-strength'
import { MISMATCH_MESSAGE, setPasswordSchema, TOO_SHORT_MESSAGE } from './set-password-schema'

describe('evaluatePassword', () => {
  it('uses the same minimum length as the API', () => {
    expect(MIN_PASSWORD_LENGTH).toBe(10)
  })

  it.each([
    ['', 'empty', false],
    ['corta123', 'too-short', false],
    ['123456789', 'too-short', false],
    ['1234567890', 'acceptable', true],
    ['abcdefghijkl', 'acceptable', true],
    ['Abcdefgh1234', 'good', true],
    ['Abcdefghij1234!', 'strong', true],
  ])('rates %j as %s', (password, level, meetsMinimum) => {
    const strength = evaluatePassword(password)

    expect(strength.level).toBe(level)
    expect(strength.meetsMinimum).toBe(meetsMinimum)
  })

  it('fills more segments as the password improves', () => {
    const filled = ['', 'corta', '1234567890', 'Abcdefgh1234', 'Abcdefghij1234!'].map(
      (password) => evaluatePassword(password).filledSegments,
    )

    expect(filled).toEqual([0, 1, 2, 3, 4])
  })
})

describe('setPasswordSchema', () => {
  it('requires the minimum length', () => {
    const result = setPasswordSchema.safeParse({ password: 'corta', confirmation: 'corta' })

    expect(result.error?.issues[0]?.message).toBe(TOO_SHORT_MESSAGE)
  })

  it('requires both fields to match', () => {
    const result = setPasswordSchema.safeParse({
      password: 'una-clave-larga',
      confirmation: 'otra-clave-larga',
    })

    expect(result.error?.issues.map((issue) => issue.message)).toContain(MISMATCH_MESSAGE)
  })

  it('accepts a long enough password written twice, spaces included', () => {
    expect(
      setPasswordSchema.safeParse({ password: ' con espacios ', confirmation: ' con espacios ' })
        .success,
    ).toBe(true)
  })
})
