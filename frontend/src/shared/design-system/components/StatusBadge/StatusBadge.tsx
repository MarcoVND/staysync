import type { CSSProperties } from 'react'

import {
  EMAIL_STATUS_APPEARANCE,
  HOTEL_STATUS_APPEARANCE,
  LOCATION_STATUS_APPEARANCE,
  MAINTENANCE_STATUS_APPEARANCE,
  RESERVATION_STATUS_APPEARANCE,
  ROOM_STATUS_APPEARANCE,
  ROOM_TYPE_STATUS_APPEARANCE,
  EXTRA_CHARGE_STATUS_APPEARANCE,
  SEASON_STATUS_APPEARANCE,
  USER_STATUS_APPEARANCE,
  type CatalogStatus,
  type EmailStatus,
  type HotelStatus,
  type MaintenanceStatus,
  type ReservationStatus,
  type RoomStatus,
  type UserStatus,
} from '../../status/status-map'
import styles from './StatusBadge.module.css'

export type StatusBadgeProps =
  | { kind: 'room'; status: RoomStatus }
  | { kind: 'reservation'; status: ReservationStatus }
  | { kind: 'user'; status: UserStatus }
  | { kind: 'email'; status: EmailStatus }
  | { kind: 'maintenance'; status: MaintenanceStatus }
  | { kind: 'location'; status: CatalogStatus }
  | { kind: 'room_type'; status: CatalogStatus }
  | { kind: 'season'; status: CatalogStatus }
  | { kind: 'extra_charge'; status: CatalogStatus }
  | { kind: 'hotel'; status: HotelStatus }

function appearanceOf(props: StatusBadgeProps) {
  switch (props.kind) {
    case 'room':
      return ROOM_STATUS_APPEARANCE[props.status]
    case 'reservation':
      return RESERVATION_STATUS_APPEARANCE[props.status]
    case 'user':
      return USER_STATUS_APPEARANCE[props.status]
    case 'email':
      return EMAIL_STATUS_APPEARANCE[props.status]
    case 'maintenance':
      return MAINTENANCE_STATUS_APPEARANCE[props.status]
    case 'location':
      return LOCATION_STATUS_APPEARANCE[props.status]
    case 'room_type':
      return ROOM_TYPE_STATUS_APPEARANCE[props.status]
    case 'season':
      return SEASON_STATUS_APPEARANCE[props.status]
    case 'extra_charge':
      return EXTRA_CHARGE_STATUS_APPEARANCE[props.status]
    case 'hotel':
      return HOTEL_STATUS_APPEARANCE[props.status]
  }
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
