import { apiRequest } from '../api'
import { createAuthenticatedClient, type SessionLostReason } from './authenticated-client'
import { createSessionGuard, loginPathFor } from './session-guard'
import { createSessionStore, type Session } from './session-store'

/** The user returned by `POST /api/auth/login`, `/refresh` and `GET /api/auth/me`. */
export interface HotelUser {
  id: number
  full_name: string
  email: string
  role: 'manager' | 'receptionist' | 'housekeeping'
  location_id: number | null
  hotel_name: string
  hotel_timezone: string
  home_module: string
  modules: string[]
}

interface SessionResponse {
  access_token: string
  token_type: 'bearer'
  expires_in: number
  user: HotelUser
}

/** The session of the HOTEL app. The admin panel has its own store (`panel-session.ts`). */
export const hotelSessionStore = createSessionStore<HotelUser>()

/** The refresh token travels only in the httpOnly cookie, which is why `credentials: 'include'`. */
export async function requestHotelRefresh(): Promise<Session<HotelUser>> {
  const response = await apiRequest<SessionResponse>('/auth/refresh', {
    method: 'POST',
    credentials: 'include',
  })
  return { accessToken: response.access_token, user: response.user }
}

let goToLogin: (path: string) => void = (path) => {
  window.location.assign(path)
}

/** The router registers how to navigate, so a lost session goes back to `/login` without a reload. */
export function setLoginNavigator(navigate: (path: string) => void) {
  goToLogin = navigate
}

export const hotelClient = createAuthenticatedClient({
  store: hotelSessionStore,
  refresh: requestHotelRefresh,
  onSessionLost: (reason: SessionLostReason) => {
    goToLogin(loginPathFor(reason))
  },
})

export const requireHotelSession = createSessionGuard(hotelClient)
