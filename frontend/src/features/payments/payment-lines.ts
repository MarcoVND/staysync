import { moneyRule } from '../../shared/forms/field-rules'
import { formatMxn } from '../../shared/format'
import type { PaymentLineInput, PaymentMethod } from './payments-api'

export const MAX_PAYMENT_LINES = 6

/** What the receptionist types in one line: texts, because the inputs are texts. */
export interface PaymentLineDraft {
  key: number
  method: PaymentMethod
  amount: string
  /** Cash only: what the guest handed over. Empty means the exact amount. */
  received: string
  /** Transfer and terminal only. */
  reference: string
}

export interface PaymentLineErrors {
  amount?: string
  received?: string
  reference?: string
}

const AMOUNT_RULE = moneyRule('Escribe el monto', 'El monto debe ser mayor a 0')
const RECEIVED_RULE = moneyRule(null, 'Lo recibido no puede ser negativo')

export const REFERENCE_REQUIRED_MESSAGE = 'Captura la referencia'
export const REFERENCE_MAX_LENGTH = 60

/** Pesos typed as text to integer cents (no float drift): null when it is empty or not an amount. */
export function toCents(text: string): number | null {
  const value = text.trim()
  if (value === '' || !/^\d+(\.\d{1,2})?$/.test(value)) return null
  const [pesos = '0', decimals = ''] = value.split('.')
  return Number(pesos) * 100 + Number(decimals.padEnd(2, '0'))
}

export function formatCents(cents: number): string {
  return formatMxn(cents / 100)
}

export function newLineDraft(key: number, amount = ''): PaymentLineDraft {
  return { key, method: 'cash', amount, received: '', reference: '' }
}

export function lineAmountCents(line: PaymentLineDraft): number {
  return toCents(line.amount) ?? 0
}

/** The change of a cash line, live: what was received beyond the amount (never negative). */
export function lineChangeCents(line: PaymentLineDraft): number {
  if (line.method !== 'cash') return 0
  const amount = toCents(line.amount)
  const received = toCents(line.received)
  if (amount === null || received === null) return 0
  return Math.max(0, received - amount)
}

export function totalCents(lines: readonly PaymentLineDraft[]): number {
  return lines.reduce((sum, line) => sum + lineAmountCents(line), 0)
}

export function totalChangeCents(lines: readonly PaymentLineDraft[]): number {
  return lines.reduce((sum, line) => sum + lineChangeCents(line), 0)
}

/** The same rules as the API: amount above 0, cash received not below the amount, reference outside cash. */
export function validateLine(line: PaymentLineDraft): PaymentLineErrors {
  const errors: PaymentLineErrors = {}
  const amountMessage = AMOUNT_RULE(line.amount.trim())
  const amount = toCents(line.amount)
  if (amountMessage) errors.amount = amountMessage
  else if (amount === 0) errors.amount = 'El monto debe ser mayor a 0'

  if (line.method === 'cash') {
    const receivedMessage = RECEIVED_RULE(line.received.trim())
    const received = toCents(line.received)
    if (receivedMessage) errors.received = receivedMessage
    else if (received !== null && amount !== null && received < amount) {
      errors.received = 'Lo recibido no puede ser menor al monto'
    }
  } else {
    const reference = line.reference.trim()
    if (reference === '') errors.reference = REFERENCE_REQUIRED_MESSAGE
    else if (reference.length > REFERENCE_MAX_LENGTH) {
      errors.reference = `La referencia admite máximo ${String(REFERENCE_MAX_LENGTH)} caracteres`
    }
  }
  return errors
}

export function hasErrors(errors: PaymentLineErrors): boolean {
  return Object.keys(errors).length > 0
}

/** The message under the lines when the total is wrong (null when it is fine). */
export function totalError(totalInCents: number, balanceCents: number | null): string | null {
  if (totalInCents <= 0) return 'Captura al menos un monto'
  if (balanceCents !== null && totalInCents > balanceCents) {
    return `El total no puede rebasar el saldo pendiente de ${formatCents(balanceCents)}`
  }
  return null
}

export function lineToInput(line: PaymentLineDraft): PaymentLineInput {
  const amount = line.amount.trim()
  if (line.method === 'cash') {
    const received = line.received.trim()
    return received === ''
      ? { method: 'cash', amount }
      : { method: 'cash', amount, amount_received: received }
  }
  return { method: line.method, amount, reference: line.reference.trim() }
}
