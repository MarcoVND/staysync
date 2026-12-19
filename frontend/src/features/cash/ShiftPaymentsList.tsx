import { Link } from 'react-router'

import { Table, useIsDesktop, type TableColumn } from '../../shared/design-system'
import { formatMxn, formatTime, type TimeZone } from '../../shared/format'
import { reservationPath } from '../availability/new-reservation-path'
import {
  PAYMENT_CONCEPT_LABELS,
  PAYMENT_METHOD_LABELS,
  receiptPath,
} from '../payments/payments-api'
import type { ShiftPaymentRecord } from './cash-api'
import styles from './ShiftPaymentsList.module.css'

function methodsOf(payment: ShiftPaymentRecord): string {
  const methods = [...new Set(payment.lines.map((line) => line.method))]
  return methods.map((method) => PAYMENT_METHOD_LABELS[method]).join(', ')
}

function columnsFor(timeZone: TimeZone): TableColumn<ShiftPaymentRecord>[] {
  return [
    { id: 'time', header: 'Hora', cell: (payment) => formatTime(payment.created_at, timeZone) },
    {
      id: 'receipt',
      header: 'Comprobante',
      cell: (payment) => (
        <Link to={receiptPath(payment.payment_id)} className={styles.link}>
          {payment.receipt_number}
        </Link>
      ),
    },
    {
      id: 'folio',
      header: 'Reservación',
      cell: (payment) => (
        <Link to={reservationPath(payment.reservation_id)} className={styles.link}>
          {payment.folio}
        </Link>
      ),
    },
    { id: 'concept', header: 'Concepto', cell: (payment) => PAYMENT_CONCEPT_LABELS[payment.concept] },
    { id: 'methods', header: 'Métodos', cell: methodsOf },
    { id: 'total', header: 'Monto', align: 'end', cell: (payment) => formatMxn(payment.total) },
  ]
}

export interface ShiftPaymentsListProps {
  payments: readonly ShiftPaymentRecord[]
  timeZone: TimeZone
}

/** The payments of a shift: a table on a computer, cards on a phone. */
export function ShiftPaymentsList({ payments, timeZone }: ShiftPaymentsListProps) {
  const isDesktop = useIsDesktop()
  if (isDesktop) {
    return (
      <Table
        caption="Cobros del turno"
        columns={columnsFor(timeZone)}
        rows={payments}
        getRowId={(payment) => payment.payment_id}
      />
    )
  }
  return (
    <ul className={styles.cards} aria-label="Cobros del turno">
      {payments.map((payment) => (
        <li key={payment.payment_id} className={styles.card}>
          <header className={styles.cardHeader}>
            <Link to={receiptPath(payment.payment_id)} className={styles.link}>
              {payment.receipt_number}
            </Link>
            <strong>{formatMxn(payment.total)}</strong>
          </header>
          <p className={styles.meta}>
            {formatTime(payment.created_at, timeZone)} · {PAYMENT_CONCEPT_LABELS[payment.concept]}
          </p>
          <p className={styles.meta}>
            <Link to={reservationPath(payment.reservation_id)} className={styles.link}>
              {payment.folio}
            </Link>{' '}
            · {methodsOf(payment)}
          </p>
        </li>
      ))}
    </ul>
  )
}
