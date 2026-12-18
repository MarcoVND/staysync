import { hotelClient } from '../../shared/auth'
import type { ReservationStatus } from '../../shared/design-system'
import type { ReservationCharge } from './reservation-charges-api'
import type { ReservationAccount, ReservationPayment, ReservationRoom } from './reservations-api'

/** The catalog charge the API offers when the guest leaves after the check-out time; the screen never adds it by itself. */
export interface LateCheckoutSuggestion {
  extra_charge_type_id: number
  name: string
  suggested_amount: string
}

/** `GET /api/reservaciones/{id}/estado-cuenta`: lodging per night and room, charges, payments with their methods and the totals. */
export interface AccountStatement {
  reservation_id: number
  folio: string
  status: ReservationStatus
  guest_name: string
  hotel_timezone: string
  actual_check_out_at: string | null
  rooms: ReservationRoom[]
  charges: ReservationCharge[]
  payments: ReservationPayment[]
  account: ReservationAccount
  late_checkout_suggestion: LateCheckoutSuggestion | null
}

/** `POST /api/reservaciones/{id}/checkout`. */
export interface CheckedOut {
  reservation_id: number
  status: ReservationStatus
  dirty_room_ids: number[]
  cleaning_task_room_ids: number[]
}

export const checkOutQueryKeys = {
  // Under `reservations`: a payment or a charge refreshes the statement with everything else.
  statement: (reservationId: number) =>
    ['reservations', 'account-statement', reservationId] as const,
}

export function fetchAccountStatement(reservationId: number): Promise<AccountStatement> {
  return hotelClient.request<AccountStatement>(
    `/reservaciones/${String(reservationId)}/estado-cuenta`,
  )
}

export function checkOutReservation(reservationId: number): Promise<CheckedOut> {
  return hotelClient.request<CheckedOut>(`/reservaciones/${String(reservationId)}/checkout`, {
    method: 'POST',
  })
}
