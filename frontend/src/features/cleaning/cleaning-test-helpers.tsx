import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import type { ReactNode } from 'react'
import { MemoryRouter, Route, Routes } from 'react-router'

import { ToastProvider } from '../../shared/design-system'
import { UrlProbe } from '../../shared/testing/UrlProbe'
import { Component as CleaningPage } from './CleaningPage'
import type { CleaningStaffMember, CleaningTask } from './cleaning-api'

export const LOCATIONS = [
  { id: 10, name: 'Centro' },
  { id: 20, name: 'Torre Norte' },
]

/** The tests run «now» at 2026-03-10 18:00 UTC = 12:00 in Mexico City. */
export const NOW = new Date('2026-03-10T18:00:00Z')

export function cleaningTask(overrides: Partial<CleaningTask> = {}): CleaningTask {
  return {
    id: 1,
    status: 'pending',
    room: { id: 1, code: '101', location_id: 10, location_name: 'Centro' },
    created_at: '2026-03-10T16:50:00Z',
    assignee: null,
    assigned_by: null,
    assigned_at: null,
    started_at: null,
    finished_at: null,
    ...overrides,
  }
}

/** One task of each column, in two locations. */
export function sampleTasks(): CleaningTask[] {
  return [
    cleaningTask({ id: 1 }),
    cleaningTask({
      id: 2,
      status: 'assigned',
      room: { id: 2, code: '102', location_id: 10, location_name: 'Centro' },
      assignee: { id: 5, full_name: 'Mari Limpia' },
      assigned_by: { id: 1, full_name: 'Rosa Recepción' },
      assigned_at: '2026-03-10T17:00:00Z',
    }),
    cleaningTask({
      id: 3,
      status: 'in_progress',
      room: {
        id: 3,
        code: '201',
        location_id: 20,
        location_name: 'Torre Norte',
      },
      assignee: { id: 6, full_name: 'Nora Norte' },
      assigned_by: null,
      assigned_at: '2026-03-10T16:00:00Z',
      started_at: '2026-03-10T16:30:00Z',
    }),
    cleaningTask({
      id: 4,
      status: 'done',
      room: {
        id: 4,
        code: '202',
        location_id: 20,
        location_name: 'Torre Norte',
      },
      assignee: { id: 6, full_name: 'Nora Norte' },
      assigned_by: { id: 1, full_name: 'Rosa Recepción' },
      assigned_at: '2026-03-10T15:00:00Z',
      started_at: '2026-03-10T15:30:00Z',
      finished_at: '2026-03-10T16:15:00Z',
    }),
  ]
}

export const STAFF_CENTRO: CleaningStaffMember[] = [
  { id: 5, full_name: 'Mari Limpia', open_tasks: 2 },
  { id: 7, full_name: 'Lupe Lista', open_tasks: 0 },
]

export const STAFF_NORTE: CleaningStaffMember[] = [
  { id: 6, full_name: 'Nora Norte', open_tasks: 1 },
]

export function renderCleaning(
  path = '/limpieza',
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
                  path="/limpieza"
                  element={
                    <>
                      <CleaningPage />
                      <UrlProbe />
                    </>
                  }
                />
              </Routes>
            </MemoryRouter>
          </ToastProvider>,
        )}
      </QueryClientProvider>,
    ),
  }
}
