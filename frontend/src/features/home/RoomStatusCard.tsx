import { Card, CardHeader, StatusBadge } from '../../shared/design-system'
import type { RoomStatusCount } from './daily-panel-api'
import styles from './HomePage.module.css'

/**
 * How many rooms are in each state. Not links yet: `/habitaciones` is still a placeholder without
 * a filter by status; when it accepts one, each count should open it with that status.
 */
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
            <li key={status} className={styles.roomCount}>
              <StatusBadge kind="room" status={status} />
              <strong aria-label={`${String(count)} habitaciones`}>{count}</strong>
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}
