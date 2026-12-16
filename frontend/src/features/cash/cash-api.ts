import { hotelClient } from '../../shared/auth'

/** A cash shift as `GET /api/caja/turno-actual` and `POST /api/caja/turnos` return it. */
export interface CashShiftRecord {
  id: number
  user_id: number
  location_id: number
  location_name: string
  /** A decimal string such as `1500.00`. */
  opening_float: string
  opened_at: string
  closed_at: string | null
}

export interface OpenShiftInput {
  location_id: number
  opening_float: string
}

export interface ShiftLocation {
  id: number
  name: string
}

/** The API answers 409 with this code, and the open shift in `details.shift`, on a second opening. */
export const CASH_SHIFT_ALREADY_OPEN = 'cash_shift_already_open'

export const MY_SHIFT_PATH = '/caja/mi-turno'

export const cashQueryKeys = {
  currentShift: ['cash', 'current-shift'] as const,
  // Under `['locations']`: closing or editing a location refreshes this list too.
  locations: ['locations', 'cash-register'] as const,
}

/** The open shift of the signed-in user, or `null` (a 200 with `null`) while the register is closed. */
export function fetchCurrentShift(): Promise<CashShiftRecord | null> {
  return hotelClient.request<CashShiftRecord | null>('/caja/turno-actual')
}

export function openCashShift(input: OpenShiftInput): Promise<CashShiftRecord> {
  return hotelClient.request<CashShiftRecord>('/caja/turnos', { method: 'POST', body: input })
}

/** Active locations: the ones a shift can be opened in. */
export function fetchShiftLocations(): Promise<ShiftLocation[]> {
  return hotelClient.request<ShiftLocation[]>('/locaciones')
}
