import { vi } from 'vitest'

import { ApiError } from '../api'
import { hotelClient, hotelSessionStore } from '../auth'

/** Helpers of the tests of every screen that talks to the API (users, locations, room types...). */

export type RequestHandler = (path: string, init?: { method?: string; body?: unknown }) => unknown

/** Replaces the authenticated client: the tests mock the API exactly where the screen calls it. */
export function mockApi(handler: RequestHandler) {
  return vi
    .spyOn(hotelClient, 'request')
    .mockImplementation(
      (async (path: string, init?: { method?: string; body?: unknown }) =>
        await Promise.resolve(handler(path, init))) as never,
    )
}

export function apiFailure(
  status: number,
  code: string,
  message: string,
  details = null as Record<string, unknown> | null,
) {
  return new ApiError(status, { code, message, details })
}

export function signInAs(role: 'manager' | 'receptionist' | 'housekeeping' = 'manager') {
  hotelSessionStore.setSession({
    accessToken: 'token',
    user: {
      id: 1,
      full_name: 'Ana López',
      email: 'ana@hotel.mx',
      role,
      location_id: null,
      location: null,
      hotel_name: 'Hotel Real del Gorrión',
      hotel_timezone: 'America/Mexico_City',
      home_module: 'dashboard',
      modules: [],
    },
  })
}

export function signInAsManager() {
  signInAs('manager')
}
