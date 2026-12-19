import { formatDateTime, formatMxn, formatTime, type TimeZone } from '../../shared/format'
import { PAYMENT_CONCEPT_LABELS, PAYMENT_METHOD_LABELS } from '../payments/payments-api'
import type { CashShiftDetail } from './cash-api'
import { DifferenceText } from './DifferenceText'
import styles from './CashCutSheet.module.css'

export interface CashCutSheetProps {
  detail: CashShiftDetail
  hotelName: string
  timeZone: TimeZone
}

/** The printable summary of a closed shift: on screen it is the receipt of the cut, on paper the only thing. */
export function CashCutSheet({ detail, hotelName, timeZone }: CashCutSheetProps) {
  const { shift, summary, payments } = detail
  const difference = summary.cash_difference === null ? null : Number(summary.cash_difference)
  return (
    <article className={styles.sheet} aria-label="Resumen del corte de caja">
      <header className={styles.header}>
        <h2 className={styles.hotel}>{hotelName}</h2>
        <p>Corte de caja · {shift.location_name}</p>
      </header>
      <dl className={styles.facts}>
        <div>
          <dt>Recepcionista</dt>
          <dd>{shift.user_name}</dd>
        </div>
        <div>
          <dt>Apertura</dt>
          <dd>{formatDateTime(shift.opened_at, timeZone)}</dd>
        </div>
        {shift.closed_at && (
          <div>
            <dt>Cierre</dt>
            <dd>{formatDateTime(shift.closed_at, timeZone)}</dd>
          </div>
        )}
      </dl>
      <dl className={styles.facts}>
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
        <div className={styles.strong}>
          <dt>Total cobrado</dt>
          <dd>{formatMxn(summary.total_collected)}</dd>
        </div>
      </dl>
      <dl className={styles.facts}>
        <div>
          <dt>Fondo inicial</dt>
          <dd>{formatMxn(summary.opening_float)}</dd>
        </div>
        <div>
          <dt>Efectivo esperado</dt>
          <dd>{formatMxn(summary.expected_cash)}</dd>
        </div>
        {summary.counted_cash !== null && (
          <div>
            <dt>Efectivo contado</dt>
            <dd>{formatMxn(summary.counted_cash)}</dd>
          </div>
        )}
        {difference !== null && (
          <div className={styles.strong}>
            <dt>Diferencia</dt>
            <dd>
              <DifferenceText difference={difference} />
            </dd>
          </div>
        )}
      </dl>
      {shift.notes && <p className={styles.notes}>Observaciones: {shift.notes}</p>}
      <section aria-label="Cobros">
        <h3 className={styles.listTitle}>Cobros ({payments.length})</h3>
        <ul className={styles.payments}>
          {payments.map((payment) => (
            <li key={payment.payment_id}>
              <span>
                {formatTime(payment.created_at, timeZone)} · {payment.receipt_number} ·{' '}
                {payment.folio} · {PAYMENT_CONCEPT_LABELS[payment.concept]} ·{' '}
                {[...new Set(payment.lines.map((line) => PAYMENT_METHOD_LABELS[line.method]))].join(', ')}
              </span>
              <span className={styles.amount}>{formatMxn(payment.total)}</span>
            </li>
          ))}
        </ul>
      </section>
      <p className={styles.signature}>Firma de quien entrega: ______________________</p>
    </article>
  )
}
