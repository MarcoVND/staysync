import { Lock, LockOpen } from 'lucide-react'

import { Button } from '../../../shared/design-system'
import { formatMxn, formatTime, type TimeZone } from '../../../shared/format'
import type { CashShift } from '../shell-data'
import styles from './CashShiftIndicator.module.css'

export interface CashShiftIndicatorProps {
  /** The open shift, or null when the cash register is closed. */
  shift: CashShift | null
  timeZone: TimeZone
  onOpenShift: () => void
}

/** «Turno abierto desde 09:00 · fondo $1,000.00» or the «Abrir turno» button. */
export function CashShiftIndicator({ shift, timeZone, onOpenShift }: CashShiftIndicatorProps) {
  if (shift === null) {
    return (
      <div className={styles.closed}>
        <Lock size={16} aria-hidden="true" />
        <span className={styles.closedText}>Sin turno abierto</span>
        <Button variant="secondary" onClick={onOpenShift}>
          Abrir turno
        </Button>
      </div>
    )
  }

  return (
    <p className={styles.open}>
      <LockOpen size={16} aria-hidden="true" />
      <span>
        Turno abierto desde {formatTime(shift.openedAt, timeZone)} · fondo{' '}
        {formatMxn(shift.openingFloat)}
      </span>
    </p>
  )
}
