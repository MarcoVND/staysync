import { hotelClient } from '../../shared/auth'

export type RoomCategory = 'room' | 'apartment'

/** How each category is called on screen. The category only changes the label, never a rule. */
export const ROOM_CATEGORY_LABELS: Readonly<Record<RoomCategory, string>> = {
  room: 'Habitación',
  apartment: 'Departamento',
}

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
