import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import type { ReactNode } from 'react'
import { MemoryRouter, Route, Routes } from 'react-router'

import { ToastProvider } from '../../shared/design-system'
import { UrlProbe } from '../../shared/testing/UrlProbe'
import { Component as RoomBoardPage } from './RoomBoardPage'
import type { RoomBoardEntry } from './room-board-api'

export function boardRoom(overrides: Partial<RoomBoardEntry> = {}): RoomBoardEntry {
  return {
    id: 1,
    code: '101',
    room_type: { id: 1, name: 'Doble' },
    location: { id: 10, name: 'Centro' },
    status: 'available',
    current_guest: null,
    next_arrival: null,
    cleaning_task: null,
    open_maintenance_reports: { count: 0, items: [] },
    ...overrides,
  }
}

export const LOCATIONS = [
  { id: 10, name: 'Centro' },
  { id: 20, name: 'Torre Norte' },
]

/** A small hotel: one room of each state, in two locations. */
export function sampleBoard(): RoomBoardEntry[] {
  return [
    boardRoom({
      id: 1,
      code: '101',
      status: 'occupied',
      current_guest: {
        name: 'Ana Pérez',
        reservation_id: 7,
        folio: 'R-0007',
        check_in_date: '2026-03-09',
        check_out_date: '2026-03-12',
      },
    }),
    boardRoom({
      id: 2,
      code: '102',
      status: 'available',
      next_arrival: {
        reservation_id: 8,
        folio: 'R-0008',
        guest_name: 'Beto Ruiz',
        check_in_date: '2026-03-15',
        check_out_date: '2026-03-17',
      },
    }),
    boardRoom({
      id: 3,
      code: '201',
      location: { id: 20, name: 'Torre Norte' },
      status: 'dirty',
      cleaning_task: {
        id: 5,
        status: 'assigned',
        assignee: { id: 3, full_name: 'Mari Limpia' },
      },
    }),
    boardRoom({
      id: 4,
      code: '202',
      location: { id: 20, name: 'Torre Norte' },
      status: 'out_of_service',
      open_maintenance_reports: {
        count: 4,
        items: [
          {
            id: 1,
            description: 'Regadera rota',
            status: 'open',
            blocks_room: true,
            created_at: '2026-03-10T15:00:00Z',
          },
          {
            id: 2,
            description: 'Foco fundido',
            status: 'in_progress',
            blocks_room: false,
            created_at: '2026-03-09T15:00:00Z',
          },
        ],
      },
    }),
    boardRoom({
      id: 5,
      code: '203',
      location: { id: 20, name: 'Torre Norte' },
      status: 'cleaning',
    }),
  ]
}

export function renderBoard(
  path = '/habitaciones',
  client?: QueryClient,
  /** Wraps the screen inside the query client (the realtime channel needs it). */
  wrap: (screen: ReactNode) => ReactNode = (screen) => screen,
) {
  const queryClient = client ?? new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return {
    queryClient,
    ...render(
      <QueryClientProvider client={queryClient}>
        {wrap(
          <ToastProvider>
            <MemoryRouter initialEntries={[path]}>
              <Routes>
                <Route
                  path="/habitaciones"
                  element={
                    <>
                      <RoomBoardPage />
                      <UrlProbe />
                    </>
                  }
                />
                <Route path="/reservaciones/:id" element={<h1>Detalle de reservación</h1>} />
              </Routes>
            </MemoryRouter>
          </ToastProvider>,
        )}
      </QueryClientProvider>,
    ),
  }
}
