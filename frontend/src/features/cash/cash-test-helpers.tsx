import { RouterProvider, createMemoryRouter } from 'react-router'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'

import { ToastProvider } from '../../shared/design-system'
import { Component as PrivateLayout } from '../../app/layouts/PrivateLayout'
import { MY_SHIFT_PATH, type CashShiftRecord, type ShiftLocation } from './cash-api'

export function cashShiftRecord(overrides: Partial<CashShiftRecord> = {}): CashShiftRecord {
  return {
    id: 5,
    user_id: 1,
    location_id: 1,
    location_name: 'Torre Norte',
    opening_float: '1500.00',
    opened_at: '2026-03-01T15:00:00Z',
    closed_at: null,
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
