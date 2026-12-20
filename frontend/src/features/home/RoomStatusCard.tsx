import { Link } from 'react-router'

import { Card, CardHeader, StatusBadge, ROOM_STATUS_APPEARANCE } from '../../shared/design-system'
import { roomBoardPath } from '../room-board/room-board-filters'
import type { RoomStatusCount } from './daily-panel-api'
import styles from './HomePage.module.css'

/** How many rooms are in each state; each count is a link to the room board filtered by that state. */
export function RoomStatusCard({ counts }: { counts: readonly RoomStatusCount[] }) {
  const total = counts.reduce((sum, { count }) => sum + count, 0)
  return (
    <Card aria-label="Habitaciones">
      <CardHeader
        title="Habitaciones"
        description="Cuántas hay en cada estado."
        actions={<span className={styles.count}>{total}</span>}
      />
      {total === 0 ? (
        <p className={styles.empty}>Aún no hay habitaciones registradas en esta locación.</p>
      ) : (
        <ul className={styles.roomCounts} aria-label="Habitaciones por estado">
          {counts.map(({ status, count }) => (
            <li key={status}>
              <Link
                to={roomBoardPath(status)}
                className={styles.roomCount}
                aria-label={`${ROOM_STATUS_APPEARANCE[status].label}: ${String(count)} ${count === 1 ? 'habitación' : 'habitaciones'}. Ver en el tablero`}
              >
                <StatusBadge kind="room" status={status} />
                <strong>{count}</strong>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}
