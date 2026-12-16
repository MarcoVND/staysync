import { hotelClient } from '../../shared/auth'
import type { RoomCategory } from '../../shared/room-kind'

// The category and its labels live in the shared room-kind module (HU-09): the category only labels.
export { ROOM_CATEGORY_LABELS, type RoomCategory } from '../../shared/room-kind'

/** A row of `GET /api/tipos-habitacion?include_inactive=true`. Prices are decimal strings («850.00»). */
export interface RoomTypeSummary {
  id: number
  name: string
  category: RoomCategory
  description: string | null
  included_capacity: number
  max_capacity: number
  base_price: string
  extra_person_price: string
  is_active: boolean
  /** Rooms assigned to the type, active or not. */
  rooms_count: number
  /** The rooms that block deactivating the type. */
  active_rooms_count: number
}

/** The editable fields, as `POST` and `PATCH /api/tipos-habitacion` take them. */
export interface RoomTypeInput {
  name: string
  category: RoomCategory
  /** `null` clears the description. */
  description: string | null
  included_capacity: number
  max_capacity: number
  /** Decimal strings with up to two decimals: money is never a float. */
  base_price: string
  extra_person_price: string
}

export const roomTypesQueryKeys = {
  all: ['room-types'] as const,
  catalog: ['room-types', 'catalog'] as const,
}

/** The manager's screen needs the closed types too, to reactivate them. */
export function fetchRoomTypeCatalog(): Promise<RoomTypeSummary[]> {
  return hotelClient.request<RoomTypeSummary[]>('/tipos-habitacion?include_inactive=true')
}

export function createRoomType(input: RoomTypeInput): Promise<RoomTypeSummary> {
  return hotelClient.request<RoomTypeSummary>('/tipos-habitacion', { method: 'POST', body: input })
}

export function updateRoomType(
  roomTypeId: number,
  changes: Partial<RoomTypeInput> & { is_active?: boolean },
): Promise<RoomTypeSummary> {
  return hotelClient.request<RoomTypeSummary>(`/tipos-habitacion/${roomTypeId}`, {
    method: 'PATCH',
    body: changes,
  })
}
