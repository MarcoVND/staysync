import { hotelClient } from '../../shared/auth'
import type { ReservationStatus, RoomStatus } from '../../shared/design-system'

/** One reservation of a section of the panel (`GET /api/panel-del-dia`). Amounts are decimal strings. */
export interface PanelReservation {
  id: number
  folio: string
  status: ReservationStatus
  guest_name: string
  room_codes: string[]
  guests_count: number
  /** `YYYY-MM-DD`: a calendar day, the same in every time zone. */
  check_in_date: string
  check_out_date: string
  balance_due: string
  /** Only reservations «Pendiente de anticipo» have it. */
  hold_expires_at: string | null
}

export interface RoomStatusCount {
  status: RoomStatus
  count: number
}

/** The open shift of the user: the two figures that matter during the day. */
export interface PanelCashShift {
  id: number
  location_id: number
  location_name: string
  opened_at: string
  expected_cash: string
  total_collected: string
}

export interface DailyPanel {
  /** The day it is at the hotel (its time zone), `YYYY-MM-DD`. */
  date: string
  arrivals: PanelReservation[]
  departures: PanelReservation[]
  expiring_holds: PanelReservation[]
  overdue_arrivals: PanelReservation[]
  room_status_counts: RoomStatusCount[]
  my_cash_shift: PanelCashShift | null
}

export const dailyPanelQueryKeys = {
  all: ['daily-panel'] as const,
  /** `null` is «every location»: each location has its own cache entry. */
  forLocation: (locationId: number | null) => ['daily-panel', locationId] as const,
}

export function fetchDailyPanel(locationId: number | null): Promise<DailyPanel> {
  const query = locationId === null ? '' : `?location_id=${String(locationId)}`
  return hotelClient.request<DailyPanel>(`/panel-del-dia${query}`)
}
