import { ApiError } from '../../shared/api'
import { hotelClient } from '../../shared/auth'
import type { EmailStatus, ReservationStatus } from '../../shared/design-system'
import type { RoomCategory } from '../../shared/room-kind'
import type { Guest, GuestInput } from '../guests/guests-api'

/** The channel through which the reservation arrived. */
export type ReservationSource = 'phone' | 'message' | 'walk_in'

export const SOURCE_LABELS: Record<ReservationSource, string> = {
  phone: 'Teléfono',
  message: 'Mensaje',
  walk_in: 'En persona',
}

/** The stable code of the 409 that says a room was taken first (HU-13). */
export const ROOM_NOT_AVAILABLE_CODE = 'room_not_available'

export interface RoomRequest {
  room_id: number
  guests: number
}

export interface StayRequest {
  check_in: string
  check_out: string
  rooms: RoomRequest[]
}

/** The guest is either registered (`guest_id`) or new (`guest`): never both. */
export interface CreateReservationRequest extends StayRequest {
  source: ReservationSource
  guest_id?: number
  guest?: GuestInput
}

/** What one night costs. Amounts are decimal strings. */
export interface QuotedNight {
  night: string
  room_rate: string
  season_id: number | null
  season_name: string | null
  extra_persons: number
  extra_person_rate: string
  total: string
}

export interface QuotedRoom {
  room_id: number
  code: string
  location: { id: number; name: string }
  room_type: { id: number; name: string; category: RoomCategory }
  guests: number
  included_capacity: number
  max_capacity: number
  extra_persons: number
  exceeds_included_capacity: boolean
  nights: QuotedNight[]
  total: string
}

/** `POST /api/reservaciones/cotizar`: the total, the deposit and when the hold ends. */
export interface ReservationQuote {
  check_in: string
  check_out: string
  nights: number
  rooms: QuotedRoom[]
  total: string
  deposit_percentage: string
  deposit_required: string
  hold_hours: number
  hold_expires_at: string
}

/** `POST /api/reservaciones`. */
export interface CreatedReservation extends ReservationQuote {
  id: number
  folio: string
  status: ReservationStatus
  source: ReservationSource
  guest: Guest
}

export const reservationQueryKeys = {
  all: ['reservations'] as const,
}

export function quoteReservation(request: StayRequest): Promise<ReservationQuote> {
  return hotelClient.request<ReservationQuote>('/reservaciones/cotizar', {
    method: 'POST',
    body: request,
  })
}

export function createReservation(request: CreateReservationRequest): Promise<CreatedReservation> {
  return hotelClient.request<CreatedReservation>('/reservaciones', {
    method: 'POST',
    body: request,
  })
}

/** True when a room of the reservation was taken by someone else: the wizard goes back to step 1. */
export function isRoomNotAvailable(error: unknown): error is ApiError {
  return error instanceof ApiError && error.status === 409 && error.code === ROOM_NOT_AVAILABLE_CODE
}

/** The emails of a reservation that can show up in «Correos enviados» (HU-29). */
export type SentEmailType =
  | 'reservation_confirmed'
  | 'arrival_reminder'
  | 'reservation_changed'
  | 'reservation_rescheduled'
  | 'reservation_cancelled'
  | 'payment_receipt'

export const SENT_EMAIL_TYPE_LABELS: Record<SentEmailType, string> = {
  reservation_confirmed: 'Confirmación de reservación',
  arrival_reminder: 'Recordatorio de llegada',
  reservation_changed: 'Cambios en la reservación',
  reservation_rescheduled: 'Reprogramación de fechas',
  reservation_cancelled: 'Cancelación',
  payment_receipt: 'Comprobante de pago',
}

/** One row of `GET /api/reservaciones/{id}/correos`. `sent_at` is empty until the provider accepts it. */
export interface SentEmail {
  id: number
  type: SentEmailType
  recipient_email: string
  status: EmailStatus
  created_at: string
  sent_at: string | null
}

export const reservationEmailsQueryKey = (reservationId: number) =>
  ['reservations', 'emails', reservationId] as const

export function fetchReservationEmails(reservationId: number): Promise<SentEmail[]> {
  return hotelClient.request<SentEmail[]>(`/reservaciones/${String(reservationId)}/correos`)
}
