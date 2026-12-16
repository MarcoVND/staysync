import { Users } from 'lucide-react'

import { Checkbox } from '../../shared/design-system'
import { formatMxn } from '../../shared/format'
import { RoomKindLabel } from '../../shared/room-kind'
import type { AvailableRoom } from './availability-api'
import styles from './AvailableRoomList.module.css'

export interface AvailableRoomListProps {
  rooms: readonly AvailableRoom[]
  nights: number
  selectedIds: readonly number[]
  onToggle: (roomId: number) => void
}

function capacityText(room: AvailableRoom): string {
  const people = room.max_capacity === 1 ? '1 persona' : `${String(room.max_capacity)} personas`
  return `Hasta ${people} (${String(room.included_capacity)} incluidas)`
}

/** The default view on a phone: one card per free room, with its type, capacity, rate and total. */
export function AvailableRoomList({ rooms, nights, selectedIds, onToggle }: AvailableRoomListProps) {
  return (
    <ul className={styles.list} aria-label="Habitaciones libres">
      {rooms.map((room) => (
        <li key={room.id} className={styles.card} data-selected={selectedIds.includes(room.id)}>
          <div className={styles.heading}>
            <Checkbox
              label={<span className={styles.code}>{room.code}</span>}
              checked={selectedIds.includes(room.id)}
              onChange={() => {
                onToggle(room.id)
              }}
            />
            <span className={styles.location}>{room.location.name}</span>
          </div>
          <RoomKindLabel name={room.room_type.name} category={room.room_type.category} />
          <p className={styles.capacity}>
            <Users size={16} aria-hidden="true" />
            {capacityText(room)}
          </p>
          <dl className={styles.prices}>
            <div>
              <dt>Tarifa por noche</dt>
              <dd>{formatMxn(room.nightly_rate)}</dd>
            </div>
            <div>
              <dt>{`Total estimado (${String(nights)} ${nights === 1 ? 'noche' : 'noches'})`}</dt>
              <dd className={styles.total}>{formatMxn(room.estimated_total)}</dd>
            </div>
          </dl>
        </li>
      ))}
    </ul>
  )
}
