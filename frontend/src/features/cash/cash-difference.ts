const MONEY_TEXT = /^(\d+)(?:\.(\d{1,2}))?$/

/** An amount of pesos (`850`, `850.5`, `850.50`) as whole cents, or `null` if it is not one. */
export function toCents(amount: string): number | null {
  const match = MONEY_TEXT.exec(amount.trim())
  if (!match) return null
  const [, pesos = '0', cents = ''] = match
  return Number(pesos) * 100 + Number(cents.padEnd(2, '0'))
}

/**
 * Counted minus expected cash, in pesos: negative means money is missing. `null` while the counted
 * amount is not a valid amount. It uses cents, so 0.1 + 0.2 style rounding never shows up.
 */
export function cashDifference(counted: string, expected: string): number | null {
  const countedCents = toCents(counted)
  const expectedCents = toCents(expected)
  if (countedCents === null || expectedCents === null) return null
  return (countedCents - expectedCents) / 100
}

export type DifferenceKind = 'even' | 'over' | 'short'

export function differenceKind(difference: number): DifferenceKind {
  if (difference === 0) return 'even'
  return difference > 0 ? 'over' : 'short'
}

export const DIFFERENCE_LABELS: Record<DifferenceKind, string> = {
  even: 'Cuadra',
  over: 'Sobrante',
  short: 'Faltante',
}
