import { apiRequest } from '../api'
import { createAuthenticatedClient, type SessionLostReason } from './authenticated-client'
import { homePathFor, type HotelRole } from './permissions'
import {
  LOGIN_PATH,
  createSessionGuard,
  createSignedInRedirect,
  loginPathFor,
} from './session-guard'
import { createSessionStore, type Session } from './session-store'

/** The user returned by `POST /api/auth/login`, `/refresh` and `GET /api/auth/me`. */
export interface HotelUser {
  id: number
  full_name: string
  email: string
  role: HotelRole
  location_id: number | null
  location: { id: number; name: string } | null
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

/** Loader of `/login`: whoever is already signed in goes straight to the home of their role. */
export const redirectSignedInHotelUser = createSignedInRedirect({
  client: hotelClient,
  store: hotelSessionStore,
  homePathOf: (user: HotelUser) => homePathFor(user.role),
})

export interface LoginCredentials {
  email: string
  password: string
}

/**
 * Signs in with email and password only (the API finds the hotel from the user) and opens the
 * session in memory; the refresh token arrives as an httpOnly cookie. Rejects with the `ApiError`
 * of the API (401 wrong data, 403 `hotel_unavailable`, 429 too many attempts).
 */
export async function loginHotelUser(credentials: LoginCredentials): Promise<HotelUser> {
  const response = await apiRequest<SessionResponse>('/auth/login', {
    method: 'POST',
    credentials: 'include',
    body: credentials,
  })
  hotelSessionStore.setSession({ accessToken: response.access_token, user: response.user })
  return response.user
}

/**
 * Reads the user again from `GET /api/auth/me` and keeps the open session with it. The hotel
 * policies change what the user object carries (the time zone of the hotel), so the screen that
 * saves them calls this to see the change right away, without a new login.
 */
export async function refreshHotelUser(): Promise<HotelUser | null> {
  const session = hotelSessionStore.getSession()
  if (session === null) return null
  const user = await hotelClient.request<HotelUser>('/auth/me')
  const current = hotelSessionStore.getSession()
  // The session may have been replaced or closed while the request was on its way.
  if (current === null || current.accessToken !== session.accessToken) return null
  hotelSessionStore.setSession({ accessToken: current.accessToken, user })
  return user
}

/** How long the logout waits for the cleanup: with a bad signal the user leaves anyway. */
const LOGOUT_CLEANUP_TIMEOUT_MS = 3000

let logoutCleanup: (() => Promise<void>) | null = null

/** What to undo while the session is still open (the pushes of this browser, TEC-09); null removes it. */
export function setLogoutCleanup(cleanup: (() => Promise<void>) | null) {
  logoutCleanup = cleanup
}

async function runLogoutCleanup(): Promise<void> {
  if (logoutCleanup === null) return
  const timeout = new Promise<void>((resolve) => {
    setTimeout(resolve, LOGOUT_CLEANUP_TIMEOUT_MS)
  })
  try {
    await Promise.race([logoutCleanup(), timeout])
  } catch {
    // It never keeps the user from leaving.
  }
}

/**
 * Ends the session: the API revokes it and clears the refresh cookie. Even if the request fails
 * (offline, already expired) the user must leave, so the local session is always cleared.
 */
export async function logoutHotelUser(): Promise<void> {
  await runLogoutCleanup()
  try {
    await hotelClient.request<undefined>('/auth/logout', { method: 'POST', credentials: 'include' })
  } catch {
    // The session ends locally anyway; the API expires it on its own.
  } finally {
    hotelSessionStore.clear()
    goToLogin(LOGIN_PATH)
  }
}
