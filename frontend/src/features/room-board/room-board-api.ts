import { hotelClient } from '../../shared/auth'
import type { RoomStatus } from '../../shared/design-system'

/** A reservation of the room: the guest in it now, or the one that arrives next. `YYYY-MM-DD` dates. */
export interface BoardCurrentGuest {
  name: string
  reservation_id: number
  folio: string
  check_in_date: string
  check_out_date: string
}

export interface BoardNextArrival {
  reservation_id: number
  folio: string
  guest_name: string
  check_in_date: string
  check_out_date: string
}

export type CleaningTaskStatus = 'pending' | 'assigned' | 'in_progress'

export interface BoardCleaningTask {
  id: number
  status: CleaningTaskStatus
  /** `null`: nobody has taken the task yet. */
  assignee: { id: number; full_name: string } | null
}

export type MaintenanceStatus = 'open' | 'in_progress'

export interface BoardMaintenanceReport {
  id: number
  description: string
  status: MaintenanceStatus
  blocks_room: boolean
  created_at: string
}

/** One card of `GET /api/habitaciones/estado`. */
export interface RoomBoardEntry {
  id: number
  code: string
  room_type: { id: number; name: string }
  location: { id: number; name: string }
  status: RoomStatus
  /** Only while the room is «Ocupada». */
  current_guest: BoardCurrentGuest | null
  /** Only when it is not «Ocupada»: the next «Confirmada» reservation. */
  next_arrival: BoardNextArrival | null
  cleaning_task: BoardCleaningTask | null
  /** `count` is every open report; `items` only the latest few. */
  open_maintenance_reports: { count: number; items: BoardMaintenanceReport[] }
}

export interface RoomBoardFilters {
  locationId: number | null
  status: RoomStatus | null
}

export const roomBoardQueryKeys = {
  // The root the realtime events invalidate (`ROOM_BOARD_KEY`): every filter has its own entry under it.
  all: ['room-board'] as const,
  list: (filters: RoomBoardFilters) => ['room-board', filters.locationId, filters.status] as const,
}

export function fetchRoomBoard(filters: RoomBoardFilters): Promise<RoomBoardEntry[]> {
  const params = new URLSearchParams()
  if (filters.locationId !== null) params.set('location_id', String(filters.locationId))
  if (filters.status !== null) params.set('status', filters.status)
  const query = params.toString()
  return hotelClient.request<RoomBoardEntry[]>(`/habitaciones/estado${query ? `?${query}` : ''}`)
}
