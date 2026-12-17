import { ApiError } from '../../shared/api'
import { hotelClient } from '../../shared/auth'

export type PaymentMethod = 'cash' | 'transfer' | 'card_terminal'
export type PaymentConcept = 'deposit' | 'balance' | 'settlement'

export const PAYMENT_METHOD_LABELS: Record<PaymentMethod, string> = {
  cash: 'Efectivo',
  transfer: 'Transferencia',
  card_terminal: 'Terminal',
}

export const PAYMENT_CONCEPT_LABELS: Record<PaymentConcept, string> = {
  deposit: 'Anticipo',
  balance: 'Saldo de hospedaje',
  settlement: 'Liquidación',
}

/** The 409 the API answers when the user has no open cash shift (RF-36). */
export const NO_OPEN_SHIFT_CODE = 'no_open_shift'

/** One line of `POST /api/reservaciones/{id}/pagos`. Amounts are decimal strings. */
export interface PaymentLineInput {
  method: PaymentMethod
  amount: string
  amount_received?: string
  reference?: string
}

export interface RegisterPaymentInput {
  concept: PaymentConcept
  lines: PaymentLineInput[]
  /**
   * The check-in screen (HU-18) sends the people it shows: the payment may then also cover the
   * extra person charge the check-in will add, so the guest pays before the charge exists.
   */
  check_in_guests?: { reservation_room_id: number; guests: number }[]
}

export interface ReceiptLine {
  method: PaymentMethod
  amount: string
  amount_received: string | null
  change: string
  reference: string | null
}

/** A receipt as `GET /api/comprobantes/{id}` returns it. */
export interface ReceiptRecord {
  payment_id: number
  reservation_id: number
  receipt_number: string
  hotel_name: string
  location_name: string
  issued_at: string
  printed_at: string | null
  folio: string
  guest_name: string
  guest_email: string | null
  concept: PaymentConcept
  cashier_name: string
  lines: ReceiptLine[]
  total: string
  change_total: string
  remaining_balance: string
}

/** The receipt plus whether this payment confirmed the reservation. */
export interface RegisteredPayment extends ReceiptRecord {
  reservation_confirmed: boolean
}

export const paymentQueryKeys = {
  receipt: (paymentId: number) => ['payments', 'receipt', paymentId] as const,
}

export function receiptPath(paymentId: number): string {
  return `/comprobantes/${paymentId}`
}

export function registerPayment(
  reservationId: number,
  input: RegisterPaymentInput,
): Promise<RegisteredPayment> {
  return hotelClient.request<RegisteredPayment>(`/reservaciones/${reservationId}/pagos`, {
    method: 'POST',
    body: input,
  })
}

export function fetchReceipt(paymentId: number): Promise<ReceiptRecord> {
  return hotelClient.request<ReceiptRecord>(`/comprobantes/${paymentId}`)
}

export function sendReceiptByEmail(paymentId: number): Promise<{ recipient_email: string }> {
  return hotelClient.request(`/comprobantes/${paymentId}/enviar`, { method: 'POST' })
}

export function markReceiptPrinted(paymentId: number): Promise<ReceiptRecord> {
  return hotelClient.request<ReceiptRecord>(`/comprobantes/${paymentId}/impreso`, {
    method: 'POST',
  })
}

export function isNoOpenShift(error: unknown): boolean {
  return error instanceof ApiError && error.status === 409 && error.code === NO_OPEN_SHIFT_CODE
}
