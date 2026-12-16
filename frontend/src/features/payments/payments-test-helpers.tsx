import { renderWithProviders } from '../../shared/testing/render-with-providers'
import type { RequestHandler } from '../../shared/testing/api-test-helpers'
import { cashShiftRecord } from '../cash/cash-test-helpers'
import type { PaymentDialogProps } from './PaymentDialog'
import { PaymentDialogHost } from './PaymentDialogHost'
import type { ReceiptRecord, RegisteredPayment } from './payments-api'

export function receiptRecord(overrides: Partial<ReceiptRecord> = {}): ReceiptRecord {
  return {
    payment_id: 31,
    reservation_id: 44,
    receipt_number: 'C-000007',
    hotel_name: 'Hotel Real del Gorrión',
    location_name: 'Torre Norte',
    issued_at: '2026-03-01T15:30:00Z',
    printed_at: null,
    folio: 'R-000044',
    guest_name: 'José Muñoz',
    guest_email: 'jose@correo.mx',
    concept: 'deposit',
    cashier_name: 'Ana López',
    lines: [
      { method: 'cash', amount: '500.00', amount_received: '600.00', change: '100.00', reference: null },
      { method: 'transfer', amount: '700.00', amount_received: null, change: '0.00', reference: 'SPEI-99' },
    ],
    total: '1200.00',
    change_total: '100.00',
    remaining_balance: '1200.00',
    ...overrides,
  }
}

export function registeredPayment(overrides: Partial<RegisteredPayment> = {}): RegisteredPayment {
  return { ...receiptRecord(), reservation_confirmed: false, ...overrides }
}

/** The cash API of the dialog: the open shift (or none) and what the payment POST answers. */
export function paymentsApi(options: {
  shift?: unknown
  onPay?: RequestHandler
}): RequestHandler {
  const { shift = cashShiftRecord(), onPay } = options
  return (path, init) => {
    if (path === '/caja/turno-actual') return shift
    if (path === '/locaciones') {
      return [{ id: 1, name: 'Torre Norte' }]
    }
    if (path === '/reservaciones/44/pagos' && init?.method === 'POST') return onPay?.(path, init)
    if (path === '/comprobantes/31') return receiptRecord()
    throw new Error(`Unexpected request ${path}`)
  }
}

export function renderPaymentDialog(props: Partial<PaymentDialogProps> = {}) {
  return renderWithProviders(<PaymentDialogHost {...props} />, {
    path: '/reservaciones/44',
    otherRoutes: { '/comprobantes/:id': <h1>Pantalla del comprobante</h1> },
  })
}
