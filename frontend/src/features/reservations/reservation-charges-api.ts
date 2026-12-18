import { hotelClient } from '../../shared/auth'

/** A row of `GET /api/reservaciones/{id}/cargos`: the description is already resolved. Amounts are decimal strings. */
export interface ReservationCharge {
  id: number
  extra_charge_type_id: number | null
  description: string
  reservation_room_id: number | null
  room_code: string | null
  quantity: number
  unit_amount: string
  subtotal: string
  created_by_id: number
  created_by_name: string
  created_at: string
}

/** `POST /api/reservaciones/{id}/cargos`: a catalog charge, or a free one («Otro») with its description. */
export interface AddChargeInput {
  extra_charge_type_id?: number
  description?: string
  reservation_room_id?: number
  quantity: number
  unit_amount: string
}

/** The stable code of the 409 that says charges only go to a reservation «En estancia». */
export const CHARGE_NOT_ALLOWED_CODE = 'charge_not_allowed'

export function fetchReservationCharges(reservationId: number): Promise<ReservationCharge[]> {
  return hotelClient.request<ReservationCharge[]>(`/reservaciones/${String(reservationId)}/cargos`)
}

export function addReservationCharge(
  reservationId: number,
  input: AddChargeInput,
): Promise<ReservationCharge> {
  return hotelClient.request<ReservationCharge>(`/reservaciones/${String(reservationId)}/cargos`, {
    method: 'POST',
    body: input,
  })
}
