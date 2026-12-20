import { Brush, User } from 'lucide-react'

import { StatusBadge } from '../../shared/design-system'
import { describeRoom, cleaningResponsible } from './room-board-labels'
import type { RoomBoardEntry } from './room-board-api'
import styles from './RoomBoard.module.css'

export interface RoomCardProps {
  room: RoomBoardEntry
  onOpen: (roomId: number) => void
}

/** One room: its code and type, its status (color AND text), the guest in it and who cleans it. A button that opens the panel. */
export function RoomCard({ room, onOpen }: RoomCardProps) {
  const responsible = cleaningResponsible(room)
  return (
    <button
      type="button"
      className={styles.card}
      data-status={room.status}
      aria-label={describeRoom(room)}
      aria-haspopup="dialog"
      onClick={() => {
        onOpen(room.id)
      }}
    >
      <span className={styles.cardHeader}>
        <span className={styles.code}>{room.code}</span>
        <span className={styles.type}>{room.room_type.name}</span>
      </span>
      <StatusBadge kind="room" status={room.status} />
      {room.current_guest && (
        <span className={styles.cardLine}>
          <User size={16} aria-hidden="true" />
          {room.current_guest.name}
        </span>
      )}
      {responsible !== null && (
        <span className={styles.cardLine}>
          <Brush size={16} aria-hidden="true" />
          {responsible === 'Sin asignar' ? 'Limpieza sin asignar' : `Limpia ${responsible}`}
        </span>
      )}
    </button>
  )
}
