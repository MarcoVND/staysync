import { classNames } from '../../shared/design-system'
import { formatDateTime, formatMxn, type TimeZone } from '../../shared/format'
import {
  PAYMENT_CONCEPT_LABELS,
  PAYMENT_METHOD_LABELS,
  type ReceiptRecord,
} from './payments-api'
import type { ReceiptFormat } from './receipt-format'
import styles from './ReceiptPage.module.css'

export interface ReceiptDocumentProps {
  receipt: ReceiptRecord
  format: ReceiptFormat
  timeZone: TimeZone
}

/** The printed receipt: the same content on a letter sheet or on an 80 mm ticket (RF-33). */
export function ReceiptDocument({ receipt, format, timeZone }: ReceiptDocumentProps) {
  const hasChange = Number(receipt.change_total) > 0
  return (
    <article
      className={classNames(styles.sheet, format === 'ticket' ? styles.ticket : styles.letter)}
      aria-label={`Comprobante ${receipt.receipt_number}`}
    >
      <header className={styles.sheetHeader}>
        <h2 className={styles.hotelName}>{receipt.hotel_name}</h2>
        <p className={styles.muted}>{receipt.location_name}</p>
        <p className={styles.receiptNumber}>
          Comprobante de pago <strong>{receipt.receipt_number}</strong>
        </p>
        <p className={styles.muted}>{formatDateTime(receipt.issued_at, timeZone)}</p>
      </header>

      <dl className={styles.facts}>
        <div>
          <dt>Folio</dt>
          <dd>{receipt.folio}</dd>
        </div>
        <div>
          <dt>Huésped</dt>
          <dd>{receipt.guest_name}</dd>
        </div>
        <div>
          <dt>Concepto</dt>
          <dd>{PAYMENT_CONCEPT_LABELS[receipt.concept]}</dd>
        </div>
      </dl>

      <ul className={styles.lines}>
        {receipt.lines.map((line, index) => (
          <li key={index}>
            <span>
              {PAYMENT_METHOD_LABELS[line.method]}
              {line.reference && <span className={styles.reference}>{` · Ref. ${line.reference}`}</span>}
              {line.amount_received !== null && (
                <span className={styles.reference}>
                  {` · Recibido ${formatMxn(line.amount_received)}`}
                </span>
              )}
            </span>
            <span className={styles.amount}>{formatMxn(line.amount)}</span>
          </li>
        ))}
      </ul>

      <dl className={styles.totals}>
        <div className={styles.grandTotal}>
          <dt>Total pagado</dt>
          <dd>{formatMxn(receipt.total)}</dd>
        </div>
        {hasChange && (
          <div>
            <dt>Cambio</dt>
            <dd>{formatMxn(receipt.change_total)}</dd>
          </div>
        )}
        <div>
          <dt>Saldo restante</dt>
          <dd>{formatMxn(receipt.remaining_balance)}</dd>
        </div>
      </dl>

      <footer className={styles.sheetFooter}>
        <p>Cobró: {receipt.cashier_name}</p>
        <p>Gracias por su preferencia.</p>
      </footer>
    </article>
  )
}
