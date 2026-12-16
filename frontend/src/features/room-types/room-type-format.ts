import type { RoomTypeSummary } from './room-types-api'

/** «2 incluidas · máx. 4». */
export function capacityLabel(
  roomType: Pick<RoomTypeSummary, 'included_capacity' | 'max_capacity'>,
): string {
  const included = roomType.included_capacity
  return `${included} ${included === 1 ? 'incluida' : 'incluidas'} · máx. ${roomType.max_capacity}`
}
