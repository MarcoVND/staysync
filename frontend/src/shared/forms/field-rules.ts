import { z } from 'zod'

const MAX_MONEY = 99_999_999.99
const MONEY = /^\d+(\.\d+)?$/
const NEGATIVE_NUMBER = /^-\s*\d/

export const WHOLE_NUMBER = /^\d+$/

/** True for text such as «-3»: a negative number, whatever follows. */
export function isNegativeNumber(value: string): boolean {
  return NEGATIVE_NUMBER.test(value)
}

/**
 * A text field whose rule returns the message to show, or nothing when the value is fine. The issue
 * is `continue`able: a form-level rule (for example «máxima ≥ incluida») still runs while another
 * field is wrong.
 */
export function checkedText(rule: (value: string) => string | undefined) {
  return z.string().trim().check((context) => {
    const message = rule(context.value)
    if (message) {
      context.issues.push({ code: 'custom', message, input: context.value, continue: true })
    }
  })
}

/**
 * The rule of an amount of pesos typed as text (the same the API applies): not negative, at most two
 * decimals. `emptyMessage` is what an empty field says; pass `null` when an empty amount is allowed.
 */
export function moneyRule(emptyMessage: string | null, negativeMessage: string) {
  return (value: string): string | undefined => {
    if (value === '') return emptyMessage ?? undefined
    if (NEGATIVE_NUMBER.test(value)) return negativeMessage
    if (!MONEY.test(value)) return 'Escribe un monto, por ejemplo 850 o 850.50'
    if (/\.\d{3,}$/.test(value)) return 'Usa máximo 2 decimales'
    if (Number(value) > MAX_MONEY) return 'El monto es demasiado grande'
    return undefined
  }
}
