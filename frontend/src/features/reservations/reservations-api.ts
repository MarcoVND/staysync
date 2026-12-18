import { ApiError } from '../../shared/api'
import { hotelClient } from '../../shared/auth'
import type { EmailStatus, ReservationStatus } from '../../shared/design-system'
import type { RoomCategory } from '../../shared/room-kind'
import type { Guest, GuestInput } from '../guests/guests-api'
import type { PaymentConcept, PaymentMethod } from '../payments/payments-api'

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
  list: (params: ReservationListParams) => ['reservations', 'list', params] as const,
  detail: (reservationId: number) => ['reservations', 'detail', reservationId] as const,
  history: (reservationId: number) => ['reservations', 'history', reservationId] as const,
  charges: (reservationId: number) => ['reservations', 'charges', reservationId] as const,
  validity: (reservationId: number) => ['reservations', 'validity', reservationId] as const,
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

/** What the staff can do with a reservation; the API lists the ones its status allows (HU-14). */
export type ReservationAction =
  | 'register_payment'
  | 'check_in'
  | 'check_out'
  | 'add_charge'
  | 'modify'
  | 'cancel'
  | 'reschedule'
  | 'mark_no_show'
  | 'rollback_status'

export type ReservationSort =
  | 'check_in'
  | 'check_out'
  | 'folio'
  | 'total'
  | 'balance'
  | 'created_at'

/** The filters of the list: they live in the URL (`reservation-list-params.ts`). Dates are `YYYY-MM-DD`. */
export interface ReservationListParams {
  statuses: ReservationStatus[]
  dateFrom: string
  dateTo: string
  /** A location id as text, or empty for all. */
  locationId: string
  q: string
  page: number
  pageSize: number
}

/** A row of `GET /api/reservaciones`: the dates span every room; the amounts come from `v_reservation_account`. */
export interface ReservationSummary {
  id: number
  folio: string
  status: ReservationStatus
  guest_id: number
  guest_name: string
  check_in_date: string | null
  check_out_date: string | null
  room_codes: string[]
  location_names: string[]
  hold_expires_at: string | null
  total: string
  paid_total: string
  balance_due: string
}

export interface ReservationPage {
  items: ReservationSummary[]
  total: number
  page: number
  page_size: number
}

export interface ReservationNight {
  night: string
  room_rate: string
  extra_persons: number
  extra_person_rate: string
  total: string
}

export interface ReservationRoom {
  id: number
  room_id: number
  room_code: string
  room_type_name: string
  location_id: number
  location_name: string
  check_in_date: string
  check_out_date: string
  guests_count: number
  /** Set when the room was freed (cancellation, no-show or expired hold). */
  released_at: string | null
  nights: ReservationNight[]
  total: string
}

export interface ReservationAccount {
  lodging_total: string
  charges_total: string
  total: string
  deposit_required: string
  deposit_paid: string
  paid_total: string
  balance_due: string
}

export interface ReservationPayment {
  payment_id: number
  receipt_number: string
  concept: PaymentConcept
  created_at: string
  total: string
  methods: PaymentMethod[]
  /** How much was paid with each method. */
  lines: { method: PaymentMethod; amount: string }[]
}

/** `GET /api/reservaciones/{id}`: the screen shows only the buttons of `allowed_actions`. */
export interface ReservationDetail {
  id: number
  folio: string
  status: ReservationStatus
  source: ReservationSource | null
  guest_id: number
  guest_name: string
  guest_phone: string
  guest_email: string | null
  deposit_percentage: string
  hold_expires_at: string | null
  confirmed_at: string | null
  actual_check_in_at: string | null
  actual_check_out_at: string | null
  cancellation_type: 'hold_expired' | 'guest_request' | null
  cancelled_at: string | null
  notes: string | null
  created_at: string
  hotel_timezone: string
  allowed_actions: ReservationAction[]
  /** The status «Regresar estado» goes back to (the immediate previous one), when that is allowed. */
  rollback_target: ReservationStatus | null
  account: ReservationAccount
  rooms: ReservationRoom[]
  payments: ReservationPayment[]
}

/** One row of `GET /api/reservaciones/{id}/historial`; no author means «Sistema». */
export interface StatusChange {
  id: number
  from_status: ReservationStatus | null
  to_status: ReservationStatus
  is_rollback: boolean
  reason: string | null
  changed_at: string
  changed_by_id: number | null
  changed_by_name: string | null
  is_system: boolean
}

export interface RollbackStatusInput {
  to_status: ReservationStatus
  reason: string
  confirmed: true
}

export function fetchReservations(params: ReservationListParams): Promise<ReservationPage> {
  const query = new URLSearchParams({
    page: String(params.page),
    page_size: String(params.pageSize),
  })
  for (const status of params.statuses) query.append('status', status)
  if (params.dateFrom) query.set('date_from', params.dateFrom)
  if (params.dateTo) query.set('date_to', params.dateTo)
  if (params.locationId) query.set('location_id', params.locationId)
  if (params.q) query.set('q', params.q)
  return hotelClient.request<ReservationPage>(`/reservaciones?${query.toString()}`)
}

export function fetchReservation(reservationId: number): Promise<ReservationDetail> {
  return hotelClient.request<ReservationDetail>(`/reservaciones/${String(reservationId)}`)
}

export function fetchStatusHistory(reservationId: number): Promise<StatusChange[]> {
  return hotelClient.request<StatusChange[]>(`/reservaciones/${String(reservationId)}/historial`)
}

export function rollbackReservationStatus(
  reservationId: number,
  input: RollbackStatusInput,
): Promise<ReservationDetail> {
  return hotelClient.request<ReservationDetail>(
    `/reservaciones/${String(reservationId)}/regresar-estado`,
    { method: 'POST', body: input },
  )
}

export interface CancelReservationInput {
  confirmed: true
  reason?: string
}

/** The reservation after being cancelled or marked as No-show, and whether the guest was emailed (HU-16). */
export interface ClosedReservation {
  reservation: ReservationDetail
  guest_notified: boolean
}

export function cancelReservation(
  reservationId: number,
  input: CancelReservationInput,
): Promise<ClosedReservation> {
  return hotelClient.request<ClosedReservation>(`/reservaciones/${String(reservationId)}/cancelar`, {
    method: 'POST',
    body: input,
  })
}

export function markReservationNoShow(reservationId: number): Promise<ClosedReservation> {
  return hotelClient.request<ClosedReservation>(`/reservaciones/${String(reservationId)}/no-show`, {
    method: 'POST',
    body: { confirmed: true },
  })
}

/** The stable code of the 409 that says the status no longer allows changing the stay (HU-15). */
export const RESERVATION_NOT_MODIFIABLE_CODE = 'reservation_not_modifiable'

/** The stable code of the 422 that says the new total is below what is already paid (HU-15). */
export const TOTAL_BELOW_PAID_CODE = 'total_below_paid'

/** `POST /api/reservaciones/{id}/cotizar-cambio`: the new stay and how it compares with the current one. */
export interface StayChangeQuote {
  check_in: string
  check_out: string
  nights: number
  rooms: QuotedRoom[]
  deposit_percentage: string
  previous_total: string
  new_total: string
  /** New total minus previous total: negative when the stay costs less. */
  difference: string
  previous_deposit_required: string
  new_deposit_required: string
  paid_total: string
  /** What is still missing to cover the new deposit; `0.00` when it is covered. */
  deposit_shortfall: string
}

/** `PATCH /api/reservaciones/{id}`: the same comparison, the status after the change and whether the guest was emailed. */
export interface ModifiedReservation extends StayChangeQuote {
  status: ReservationStatus
  guest_notified: boolean
}

export function quoteStayChange(
  reservationId: number,
  request: StayRequest,
): Promise<StayChangeQuote> {
  return hotelClient.request<StayChangeQuote>(
    `/reservaciones/${String(reservationId)}/cotizar-cambio`,
    { method: 'POST', body: request },
  )
}

export function modifyReservation(
  reservationId: number,
  request: StayRequest,
): Promise<ModifiedReservation> {
  return hotelClient.request<ModifiedReservation>(`/reservaciones/${String(reservationId)}`, {
    method: 'PATCH',
    body: request,
  })
}

/** The stable code of the 422 that says the new dates (or today) are outside the validity of the deposit (HU-17). */
export const OUTSIDE_VALIDITY_CODE = 'outside_validity'

/**
 * `GET /api/reservaciones/{id}/vigencia`: until when the deposit allows rescheduling (HU-17).
 * Every night of the new stay must be on or before `deadline`: the guest may leave the day after
 * (`latest_check_out`). `earliest_check_in` is today at the hotel.
 */
export interface ReschedulingWindow {
  confirmed_at: string
  deadline: string
  is_within_validity: boolean
  earliest_check_in: string
  latest_check_out: string
}

export function fetchReschedulingWindow(reservationId: number): Promise<ReschedulingWindow> {
  return hotelClient.request<ReschedulingWindow>(
    `/reservaciones/${String(reservationId)}/vigencia`,
  )
}

export function quoteReschedule(
  reservationId: number,
  request: StayRequest,
): Promise<StayChangeQuote> {
  return hotelClient.request<StayChangeQuote>(
    `/reservaciones/${String(reservationId)}/cotizar-reprogramacion`,
    { method: 'POST', body: request },
  )
}

export function rescheduleReservation(
  reservationId: number,
  request: StayRequest,
): Promise<ModifiedReservation> {
  return hotelClient.request<ModifiedReservation>(
    `/reservaciones/${String(reservationId)}/reprogramar`,
    { method: 'POST', body: request },
  )
}
