import {
  FormField,
  ROOM_STATUS_APPEARANCE,
  ROOM_STATUSES,
  Select,
  type RoomStatus,
  type SelectOption,
} from '../../shared/design-system'
import type { RoomBoardFilters } from './room-board-api'
import styles from './RoomBoard.module.css'

export interface RoomBoardFilterBarProps {
  filters: RoomBoardFilters
  locationOptions: readonly SelectOption[]
  onLocationChange: (locationId: number | null) => void
  onStatusChange: (status: RoomStatus | null) => void
}

const STATUS_OPTIONS: readonly SelectOption[] = [
  { value: '', label: 'Todos los estados' },
  ...ROOM_STATUSES.map((status) => ({
    value: status,
    label: ROOM_STATUS_APPEARANCE[status].label,
  })),
]

/** Location and status: two compact selects, side by side even on a phone. */
export function RoomBoardFilterBar({
  filters,
  locationOptions,
  onLocationChange,
  onStatusChange,
}: RoomBoardFilterBarProps) {
  return (
    <form
      className={styles.filters}
      aria-label="Filtros del tablero"
      onSubmit={(event) => {
        event.preventDefault()
      }}
    >
      <div className={styles.filter}>
        <FormField label="Locación">
          <Select
            options={locationOptions}
            value={filters.locationId === null ? '' : String(filters.locationId)}
            onChange={(event) => {
              onLocationChange(event.target.value === '' ? null : Number(event.target.value))
            }}
          />
        </FormField>
      </div>
      <div className={styles.filter}>
        <FormField label="Estado">
          <Select
            options={STATUS_OPTIONS}
            value={filters.status ?? ''}
            onChange={(event) => {
              const value = event.target.value
              onStatusChange(ROOM_STATUSES.find((status) => status === value) ?? null)
            }}
          />
        </FormField>
      </div>
    </form>
  )
}
