import { formatTimeLeft, useNow } from '../reservations/hold-countdown'

/** «Vence en 3 h 20 min», or «Vencido» once the hold has ended (the scheduled task cancels it within minutes). */
export function HoldCountdown({ expiresAt }: { expiresAt: string }) {
  const left = formatTimeLeft(expiresAt, useNow())
  return left === null ? <strong>Vencido</strong> : <>Vence en {left}</>
}
