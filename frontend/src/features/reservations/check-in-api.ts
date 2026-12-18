import { ApiError } from '../../shared/api'
import { hotelClient } from '../../shared/auth'
import type { ReservationDetail } from './reservations-api'

export type IdDocumentType = 'ine' | 'passport' | 'driver_license' | 'other'

export const ID_DOCUMENT_TYPE_LABELS: Record<IdDocumentType, string> = {
  ine: 'INE',
  passport: 'Pasaporte',
  driver_license: 'Licencia de conducir',
  other: 'Otra',
}

/** The stable code of the 409 that says the balance is not covered, so the check-in is not completed (RF-25). */
export const BALANCE_DUE_CODE = 'balance_due'

/** The stable code of the 409 that says a room of the reservation is «Fuera de servicio». */
export const ROOM_OUT_OF_SERVICE_CODE = 'room_out_of_service'

/** The people of one room of the reservation (`reservation_room_id` is the `id` of `ReservationRoom`). */
export interface RoomGuestsInput {
  reservation_room_id: number
  guests: number
}

export interface CheckInQuoteRoom {
  reservation_room_id: number
  room_id: number
  room_code: string
  room_type_name: string
  guests: number
  booked_guests: number
  included_capacity: number
  max_capacity: number
  additional_persons: number
  nights: number
  extra_person_price: string
  additional_amount: string
  is_out_of_service: boolean
}

/** `POST /api/reservaciones/{id}/checkin/cotizar`: the extra person charge and the account it leaves. Amounts are decimal strings. */
export interface CheckInQuote {
  reservation_id: number
  rooms: CheckInQuoteRoom[]
  additional_charge_total: string
  lodging_total: string
  charges_total: string
  total: string
  paid_total: string
  balance_due: string
  /** Rooms «Fuera de servicio»: they cannot be occupied (409 `room_out_of_service` on the check-in). */
  out_of_service_room_codes: string[]
  blocking_message: string | null
}

export interface CheckInInput {
  id_document_type: IdDocumentType
  id_document_number: string
  rooms: RoomGuestsInput[]
  /** ISO moment with offset; left out, the API takes the current one. */
  arrived_at?: string
}

/** `POST /api/reservaciones/{id}/checkin`. */
export interface CheckedIn {
  reservation: ReservationDetail
  arrived_at: string
  additional_charge_total: string
}

export const checkInQueryKeys = {
  quote: (reservationId: number, guests: readonly RoomGuestsInput[]) =>
    ['reservations', 'check-in-quote', reservationId, guests] as const,
}

export function quoteCheckIn(
  reservationId: number,
  rooms: readonly RoomGuestsInput[],
): Promise<CheckInQuote> {
  return hotelClient.request<CheckInQuote>(
    `/reservaciones/${String(reservationId)}/checkin/cotizar`,
    { method: 'POST', body: { rooms } },
  )
}

export function checkInReservation(reservationId: number, input: CheckInInput): Promise<CheckedIn> {
  return hotelClient.request<CheckedIn>(`/reservaciones/${String(reservationId)}/checkin`, {
    method: 'POST',
    body: input,
  })
}

export function isBalanceDue(error: unknown): boolean {
  return error instanceof ApiError && error.status === 409 && error.code === BALANCE_DUE_CODE
}

export function isRoomOutOfService(error: unknown): boolean {
  return (
    error instanceof ApiError && error.status === 409 && error.code === ROOM_OUT_OF_SERVICE_CODE
  )
}
