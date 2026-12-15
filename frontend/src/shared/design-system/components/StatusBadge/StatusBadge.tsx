import type { CSSProperties } from 'react'

import {
  RESERVATION_STATUS_APPEARANCE,
  ROOM_STATUS_APPEARANCE,
  type ReservationStatus,
  type RoomStatus,
} from '../../status/status-map'
import styles from './StatusBadge.module.css'

export type StatusBadgeProps =
  | { kind: 'room'; status: RoomStatus }
  | { kind: 'reservation'; status: ReservationStatus }

function appearanceOf(props: StatusBadgeProps) {
  return props.kind === 'room'
    ? ROOM_STATUS_APPEARANCE[props.status]
    : RESERVATION_STATUS_APPEARANCE[props.status]
}

/** Status of a room or a reservation. The label is always visible: color is never the only cue. */
export function StatusBadge(props: StatusBadgeProps) {
  const { label, token } = appearanceOf(props)
  const colors = {
    '--badge-bg': `var(${token}-bg)`,
    '--badge-fg': `var(${token}-fg)`,
  } as CSSProperties

  return (
    <span className={styles.badge} style={colors} data-status={props.status}>
      <span className={styles.dot} aria-hidden="true" />
      {label}
    </span>
  )
}
