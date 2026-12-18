import type { ReactNode } from 'react'
import { Link } from 'react-router'

import { ButtonLink, Card, CardHeader, StatusBadge } from '../../shared/design-system'
import { formatMxn } from '../../shared/format'
import { detailPath } from '../reservations/reservation-paths'
import type { PanelReservation } from './daily-panel-api'
import styles from './HomePage.module.css'

export interface PanelAction {
  label: string
  /** Where the quick action goes, for one reservation. */
  to: (reservation: PanelReservation) => string
}

export interface PanelReservationListProps {
  title: string
  description: string
  emptyMessage: string
  reservations: readonly PanelReservation[]
  /** What each row says besides the guest and the rooms (the stay, the balance, the time left...). */
  detail: (reservation: PanelReservation) => ReactNode
  /** A quick action for the rows it applies to; `null` hides it. */
  action?: PanelAction | null
  /** Highlights the section: something here needs attention before anything else. */
  urgent?: boolean
  /** An action is offered for a reservation only if this says so (default: every one). */
  appliesTo?: (reservation: PanelReservation) => boolean
}

function peopleText(count: number): string {
  return count === 1 ? '1 persona' : `${String(count)} personas`
}

/** A section of the panel: a card with the reservations of one kind, or a message when there are none. */
export function PanelReservationList({
  title,
  description,
  emptyMessage,
  reservations,
  detail,
  action = null,
  urgent = false,
  appliesTo = () => true,
}: PanelReservationListProps) {
  return (
    <Card
      aria-label={title}
      className={urgent && reservations.length > 0 ? styles.urgent : undefined}
    >
      <CardHeader
        title={title}
        description={description}
        actions={<span className={styles.count}>{reservations.length}</span>}
      />
      {reservations.length === 0 ? (
        <p className={styles.empty}>{emptyMessage}</p>
      ) : (
        <ul className={styles.list} aria-label={title}>
          {reservations.map((reservation) => (
            <li key={reservation.id} className={styles.row}>
              <div className={styles.rowMain}>
                <div className={styles.rowTitle}>
                  <Link to={detailPath(reservation.id)} className={styles.folioLink}>
                    {reservation.folio}
                  </Link>
                  <StatusBadge kind="reservation" status={reservation.status} />
                </div>
                <p className={styles.guest}>{reservation.guest_name}</p>
                <p className={styles.meta}>
                  {reservation.room_codes.length > 0 &&
                    `Hab. ${reservation.room_codes.join(', ')} · `}
                  {peopleText(reservation.guests_count)}
                  {Number(reservation.balance_due) > 0 && (
                    <>
                      {' · '}
                      <span className={styles.owing}>
                        Saldo {formatMxn(reservation.balance_due)}
                      </span>
                    </>
                  )}
                </p>
                <p className={styles.meta}>{detail(reservation)}</p>
              </div>
              {action && appliesTo(reservation) && (
                <ButtonLink
                  to={action.to(reservation)}
                  variant="secondary"
                  aria-label={`${action.label} de ${reservation.folio}`}
                  className={styles.rowAction}
                >
                  {action.label}
                </ButtonLink>
              )}
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}
