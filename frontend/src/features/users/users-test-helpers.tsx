import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import { vi } from 'vitest'

import { ApiError } from '../../shared/api'
import { hotelClient, hotelSessionStore } from '../../shared/auth'
import { ToastProvider } from '../../shared/design-system'
import type { UserPage, UserSummary } from './users-api'

export function userSummary(overrides: Partial<UserSummary> = {}): UserSummary {
  return {
    id: 1,
    full_name: 'Ana López',
    email: 'ana@hotel.mx',
    role: 'manager',
    location: null,
    is_active: true,
    last_login_at: null,
    pending_activation: false,
    ...overrides,
  }
}

export function userPage(items: UserSummary[], overrides: Partial<UserPage> = {}): UserPage {
  return { items, total: items.length, page: 1, page_size: 10, ...overrides }
}

export type RequestHandler = (path: string, init?: { method?: string; body?: unknown }) => unknown

/** Replaces the authenticated client: the tests mock the API exactly where the screen calls it. */
export function mockApi(handler: RequestHandler) {
  return vi.spyOn(hotelClient, 'request').mockImplementation((async (
    path: string,
    init?: { method?: string; body?: unknown },
  ) => await Promise.resolve(handler(path, init))) as never)
}

export function apiFailure(status: number, code: string, message: string, details = null as Record<string, unknown> | null) {
  return new ApiError(status, { code, message, details })
}

export function signInAsManager() {
  hotelSessionStore.setSession({
    accessToken: 'token',
    user: {
      id: 1,
      full_name: 'Ana López',
      email: 'ana@hotel.mx',
      role: 'manager',
      location_id: null,
      location: null,
      hotel_name: 'Hotel Real del Gorrión',
      hotel_timezone: 'America/Mexico_City',
      home_module: 'dashboard',
      modules: [],
    },
  })
}

export function renderWithProviders(ui: React.ReactNode) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={queryClient}>
      <ToastProvider>{ui}</ToastProvider>
    </QueryClientProvider>,
  )
}
