import { RouterProvider, createMemoryRouter } from 'react-router'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'

import { ToastProvider } from '../../shared/design-system'
import { Component as PrivateLayout } from '../../app/layouts/PrivateLayout'
import {
  MY_SHIFT_PATH,
  type CashCutPage,
  type CashCutRecord,
  type CashShiftDetail,
  type CashShiftRecord,
  type ShiftLocation,
} from './cash-api'

export function cashShiftRecord(overrides: Partial<CashShiftRecord> = {}): CashShiftRecord {
  return {
    id: 5,
    user_id: 1,
    location_id: 1,
    location_name: 'Torre Norte',
    opening_float: '1500.00',
    opened_at: '2026-03-01T15:00:00Z',
    closed_at: null,
    user_name: 'Ana López',
    counted_cash: null,
    notes: null,
    ...overrides,
  }
}

export const SHIFT_LOCATIONS: ShiftLocation[] = [
  { id: 1, name: 'Torre Norte' },
  { id: 2, name: 'Torre Sur' },
]

/** The private layout with its top bar, at `/`, and «Mi turno» as a sibling route. */
export function renderLayoutAtHome() {
  const router = createMemoryRouter(
    [
      {
        Component: PrivateLayout,
        children: [
          { path: '/', element: <h1>Pantalla</h1> },
          { path: MY_SHIFT_PATH, element: <h1>Mi turno</h1> },
        ],
      },
    ],
    { initialEntries: ['/'] },
  )
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <RouterProvider router={router} />
      </ToastProvider>
    </QueryClientProvider>,
  )
  return { router, queryClient }
}

export function cashShiftDetail(overrides: Partial<CashShiftDetail> = {}): CashShiftDetail {
  return {
    shift: cashShiftRecord(),
    summary: {
      opening_float: '1500.00',
      cash_total: '400.00',
      transfer_total: '200.00',
      terminal_total: '100.00',
      total_collected: '700.00',
      expected_cash: '1900.00',
      counted_cash: null,
      cash_difference: null,
    },
    payments: [
      {
        payment_id: 31,
        receipt_number: 'C-000031',
        created_at: '2026-03-01T16:30:00Z',
        reservation_id: 44,
        folio: 'R-000044',
        concept: 'deposit',
        lines: [
          { method: 'cash', amount: '300.00' },
          { method: 'transfer', amount: '200.00' },
        ],
        total: '500.00',
      },
      {
        payment_id: 32,
        receipt_number: 'C-000032',
        created_at: '2026-03-01T18:05:00Z',
        reservation_id: 45,
        folio: 'R-000045',
        concept: 'balance',
        lines: [
          { method: 'card_terminal', amount: '100.00' },
          { method: 'cash', amount: '100.00' },
        ],
        total: '200.00',
      },
    ],
    ...overrides,
  }
}

/** The shift once the cut is made: counted 1850 against the 1900 expected, 50 short. */
export function closedShiftDetail(): CashShiftDetail {
  const open = cashShiftDetail()
  return {
    ...open,
    shift: {
      ...open.shift,
      closed_at: '2026-03-01T23:00:00Z',
      counted_cash: '1850.00',
      notes: 'Faltó cambio',
    },
    summary: { ...open.summary, counted_cash: '1850.00', cash_difference: '-50.00' },
  }
}

export function cashCut(overrides: Partial<CashCutRecord> = {}): CashCutRecord {
  return {
    shift_id: 5,
    user_id: 2,
    user_name: 'Rosa Pérez',
    location_id: 1,
    location_name: 'Torre Norte',
    opened_at: '2026-03-01T15:00:00Z',
    closed_at: '2026-03-01T23:00:00Z',
    summary: { ...cashShiftDetail().summary, counted_cash: '1900.00', cash_difference: '0.00' },
    ...overrides,
  }
}

export function cashCutPage(items: CashCutRecord[]): CashCutPage {
  return { items, total: items.length, page: 1, page_size: 10 }
}
