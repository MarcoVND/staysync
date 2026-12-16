import type { SelectOption } from '../../shared/design-system'
import type { LocationSummary } from '../locations/locations-api'
import { ROOM_CATEGORY_LABELS, type RoomTypeSummary } from '../room-types/room-types-api'

/**
 * The locations a room can be put in: the active ones, plus the room's own when it is closed (so
 * editing a room never loses its current value; the API refuses to keep it on an active room).
 */
export function locationOptionsFor(
  locations: readonly LocationSummary[],
  currentLocationId?: number,
): SelectOption[] {
  return locations
    .filter((location) => location.is_active || location.id === currentLocationId)
    .map((location) => ({
      value: String(location.id),
      label: location.is_active ? location.name : `${location.name} (inactiva)`,
    }))
}

/** The room types a room can have; an apartment type is marked «Departamento». */
export function roomTypeOptionsFor(
  roomTypes: readonly RoomTypeSummary[],
  currentRoomTypeId?: number,
): SelectOption[] {
  return roomTypes
    .filter((roomType) => roomType.is_active || roomType.id === currentRoomTypeId)
    .map((roomType) => {
      const category = roomType.category === 'apartment' ? ` · ${ROOM_CATEGORY_LABELS.apartment}` : ''
      const closed = roomType.is_active ? '' : ' (inactivo)'
      return { value: String(roomType.id), label: `${roomType.name}${category}${closed}` }
    })
}
