import { TriangleAlert } from 'lucide-react'
import { Link } from 'react-router'

import { Notice } from '../../shared/standalone'
import { holdingReservationsOf } from './room-form-errors'
import styles from './HoldingReservationsNotice.module.css'

export interface HoldingReservationsNoticeProps {
  /** The error of the last save; it shows only when it is the 409 of a room held by reservations. */
  error: unknown
}

/** The reason of the 409 and the folios that cause it, each one a link to its reservation. */
export function HoldingReservationsNotice({ error }: HoldingReservationsNoticeProps) {
  const reservations = holdingReservationsOf(error)
  if (!reservations || !(error instanceof Error)) return null

  return (
    <Notice icon={TriangleAlert} tone="danger">
      {error.message}.
      <span className={styles.lead}>Reservaciones que la retienen:</span>
      <ul className={styles.list}>
        {reservations.map((reservation) => (
          <li key={reservation.id}>
            <Link to={`/reservaciones/${reservation.id}`}>{reservation.folio}</Link>
          </li>
        ))}
      </ul>
    </Notice>
  )
}
