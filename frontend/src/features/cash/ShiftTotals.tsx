import { formatMxn } from '../../shared/format'
import type { CashShiftSummary } from './cash-api'
import styles from './ShiftTotals.module.css'

/** What the shift collected by method, the grand total and the cash the drawer should hold. */
export function ShiftTotals({ summary }: { summary: CashShiftSummary }) {
  return (
    <dl className={styles.totals} aria-label="Totales del turno">
      <div>
        <dt>Efectivo</dt>
        <dd>{formatMxn(summary.cash_total)}</dd>
      </div>
      <div>
        <dt>Transferencia</dt>
        <dd>{formatMxn(summary.transfer_total)}</dd>
      </div>
      <div>
        <dt>Terminal</dt>
        <dd>{formatMxn(summary.terminal_total)}</dd>
      </div>
      <div className={styles.grand}>
        <dt>Total cobrado</dt>
        <dd>{formatMxn(summary.total_collected)}</dd>
      </div>
      <div>
        <dt>Fondo inicial</dt>
        <dd>{formatMxn(summary.opening_float)}</dd>
      </div>
      <div className={styles.grand}>
        <dt>Efectivo esperado</dt>
        <dd>{formatMxn(summary.expected_cash)}</dd>
      </div>
    </dl>
  )
}
