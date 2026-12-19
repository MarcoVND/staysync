import { hotelClient } from '../../shared/auth'
import type { PaymentConcept, PaymentMethod } from '../payments/payments-api'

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
  user_name: string
  /** A decimal string; `null` while the shift is open. */
  counted_cash: string | null
  notes: string | null
}

/** The cut of a shift (`v_cash_shift_summary`). Amounts are decimal strings. */
export interface CashShiftSummary {
  opening_float: string
  cash_total: string
  transfer_total: string
  terminal_total: string
  total_collected: string
  expected_cash: string
  counted_cash: string | null
  /** Counted minus expected: negative means money is missing. `null` until the cut is made. */
  cash_difference: string | null
}

export interface ShiftPaymentRecord {
  payment_id: number
  receipt_number: string
  created_at: string
  reservation_id: number
  folio: string
  concept: PaymentConcept
  lines: { method: PaymentMethod; amount: string }[]
  total: string
}

/** `GET /api/caja/turnos/{id}` and what closing the shift answers. */
export interface CashShiftDetail {
  shift: CashShiftRecord
  summary: CashShiftSummary
  payments: ShiftPaymentRecord[]
}

export interface CloseShiftInput {
  counted_cash: string
  notes?: string
}

/** A row of the history of cuts. */
export interface CashCutRecord {
  shift_id: number
  user_id: number
  user_name: string
  location_id: number
  location_name: string
  opened_at: string
  closed_at: string
  summary: CashShiftSummary
}

export interface CashCutPage {
  items: CashCutRecord[]
  total: number
  page: number
  page_size: number
}

export interface CashCutListParams {
  userId: string
  locationId: string
  /** `YYYY-MM-DD`: the day of the hotel on which the shift was closed. */
  dateFrom: string
  dateTo: string
  page: number
  pageSize: number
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

/** «Mi turno»: the open shift of the user, its payments and the cut. */
export const MY_SHIFT_PATH = '/caja'
export const CASH_CUTS_PATH = '/caja/cortes'

export const cashQueryKeys = {
  currentShift: ['cash', 'current-shift'] as const,
  shift: (shiftId: number) => ['cash', 'shift', shiftId] as const,
  cuts: (params: CashCutListParams) => ['cash', 'cuts', params] as const,
  // The users a manager can filter the cuts by.
  staff: ['users', 'cash-staff'] as const,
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

export function fetchShiftDetail(shiftId: number): Promise<CashShiftDetail> {
  return hotelClient.request<CashShiftDetail>(`/caja/turnos/${String(shiftId)}`)
}

/** The cut: the API answers the final summary. 403 if the shift is not yours, 409 if it is already closed. */
export function closeCashShift(shiftId: number, input: CloseShiftInput): Promise<CashShiftDetail> {
  return hotelClient.request<CashShiftDetail>(`/caja/turnos/${String(shiftId)}/cerrar`, {
    method: 'POST',
    body: input,
  })
}

export function fetchCashCuts(params: CashCutListParams): Promise<CashCutPage> {
  const query = new URLSearchParams({
    page: String(params.page),
    page_size: String(params.pageSize),
  })
  if (params.userId) query.set('user_id', params.userId)
  if (params.locationId) query.set('location_id', params.locationId)
  if (params.dateFrom) query.set('from', params.dateFrom)
  if (params.dateTo) query.set('to', params.dateTo)
  return hotelClient.request<CashCutPage>(`/caja/turnos?${query.toString()}`)
}
