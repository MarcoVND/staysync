import { ROOM_STATUSES, StatusBadge } from '../../shared/design-system'
import styles from './RoomBoard.module.css'

/** The five states with their color and text: what each color of the cards means. */
export function RoomStatusLegend() {
  return (
    <ul className={styles.legend} aria-label="Leyenda de colores">
      {ROOM_STATUSES.map((status) => (
        <li key={status}>
          <StatusBadge kind="room" status={status} />
        </li>
      ))}
    </ul>
  )
}
