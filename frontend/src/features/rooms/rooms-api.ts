import { hotelClient } from '../../shared/auth'
import type { RoomStatus } from '../../shared/design-system'
import type { RoomCategory } from '../room-types/room-types-api'

/** A row of `GET /api/habitaciones?include_inactive=true`. */
export interface RoomSummary {
  id: number
  code: string
  location: { id: number; name: string }
  /** `category` only changes the label («Departamento»); no rule reads it. */
  room_type: { id: number; name: string; category: RoomCategory }
  /** Operational status: it changes with check-in/out, housekeeping and maintenance, never here. */
  status: RoomStatus
  is_active: boolean
  notes: string | null
}

/** The editable fields, as `POST` and `PATCH /api/habitaciones` take them. */
export interface RoomInput {
  code: string
  location_id: number
  room_type_id: number
  /** `null` clears the notes. */
  notes: string | null
}

/** A reservation that holds a room in the future: the 409 of deactivating or moving it lists them. */
export interface HoldingReservation {
  id: number
  folio: string
}

export const ROOM_HAS_ACTIVE_RESERVATIONS = 'room_has_active_reservations'

export const roomsQueryKeys = {
  all: ['rooms'] as const,
  catalog: ['rooms', 'catalog'] as const,
}

/** The manager's screen needs the closed rooms too, to reactivate them. */
export function fetchRoomCatalog(): Promise<RoomSummary[]> {
  return hotelClient.request<RoomSummary[]>('/habitaciones?include_inactive=true')
}

export function createRoom(input: RoomInput): Promise<RoomSummary> {
  return hotelClient.request<RoomSummary>('/habitaciones', { method: 'POST', body: input })
}

export function updateRoom(
  roomId: number,
  changes: Partial<RoomInput> & { is_active?: boolean },
): Promise<RoomSummary> {
  return hotelClient.request<RoomSummary>(`/habitaciones/${roomId}`, {
    method: 'PATCH',
    body: changes,
  })
}
