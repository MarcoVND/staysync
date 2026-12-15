const MEXICAN_PESO_FORMATTER = new Intl.NumberFormat('es-MX', {
  style: 'currency',
  currency: 'MXN',
})

/** Formats an amount as Mexican pesos, e.g. `$1,250.50`. Accepts the decimal strings the API sends. */
export function formatMxn(amount: number | string): string {
  const numericAmount = typeof amount === 'string' ? Number(amount) : amount
  if (!Number.isFinite(numericAmount)) throw new RangeError(`Invalid amount: ${String(amount)}`)
  return MEXICAN_PESO_FORMATTER.format(numericAmount)
}
