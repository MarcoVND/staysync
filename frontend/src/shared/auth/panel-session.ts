import { apiRequest, type ApiRequestInit } from '../api'
import { createAuthenticatedClient, type AuthenticatedClient } from './authenticated-client'
import type { PanelModule, PanelRole } from './panel-permissions'
import { createSessionGuard, createSignedInRedirect, loginPathFor } from './session-guard'
import { createSessionStore, type Session } from './session-store'

const API = '/plataforma'
export const PANEL_LOGIN_PATH = '/admin/login'
export const PANEL_HOME_PATH = '/admin/hoteles'
export const DEFAULT_PANEL_IDLE_TIMEOUT_MS = 30 * 60 * 1000

/** The member returned by the login, the refresh and `GET /api/plataforma/auth/me`. */
export interface PanelUser {
  id: number
  full_name: string
  email: string
  role: PanelRole
  mfa_enabled: boolean
  modules: PanelModule[]
}

interface PanelSessionResponse {
  status: 'authenticated'
  access_token: string
  expires_in: number
  idle_timeout: number
  user: PanelUser
}

type LoginResponse =
  | PanelSessionResponse
  | { status: 'mfa_required'; mfa_token: string; expires_in: number }
  | { status: 'mfa_setup_required'; setup_token: string; expires_in: number }

/**
 * The session of the admin panel (`/admin`). It is a different store from the hotel app's, with
 * its own cookie and endpoints (`/api/plataforma/auth`), so the two sessions never mix.
 */
export const panelSessionStore = createSessionStore<PanelUser>()

// --- Inactivity: the API closes the session after some time without requests ---

/** Tabs share the session, so they also share the moment of its last request (only a timestamp). */
const LAST_CONTACT_KEY = 'staysync.panel.last-contact'

let idleTimeoutMs = DEFAULT_PANEL_IDLE_TIMEOUT_MS
let lastContactAt = Date.now()

function sharedLastContact(): number {
  try {
    return Number(window.localStorage.getItem(LAST_CONTACT_KEY)) || 0
  } catch {
    return 0 // Storage blocked by the browser: this tab counts alone.
  }
}

/** When the API will consider the session idle, counted from the last request it answered. */
export function panelIdleDeadline(): number {
  return Math.max(lastContactAt, sharedLastContact()) + idleTimeoutMs
}

function recordContact() {
  lastContactAt = Date.now()
  try {
    window.localStorage.setItem(LAST_CONTACT_KEY, String(lastContactAt))
  } catch {
    // Same as above.
  }
}

function sessionFrom(response: PanelSessionResponse): Session<PanelUser> {
  idleTimeoutMs = response.idle_timeout * 1000
  recordContact()
  return { accessToken: response.access_token, user: response.user }
}

function openSession(response: PanelSessionResponse) {
  panelSessionStore.setSession(sessionFrom(response))
}

// --- Client ---

let goToLogin: (path: string) => void = (path) => {
  window.location.assign(path)
}

/** The router registers how to navigate, so a lost session goes to the login without a reload. */
export function setPanelLoginNavigator(navigate: (path: string) => void) {
  goToLogin = navigate
}

let refreshInFlight: Promise<Session<PanelUser>> | null = null

/** One at a time: each refresh replaces the cookie, so two at once would cancel each other. */
function requestPanelRefresh(): Promise<Session<PanelUser>> {
  refreshInFlight ??= apiRequest<PanelSessionResponse>(`${API}/auth/refresh`, {
    method: 'POST',
    credentials: 'include',
  })
    .then(sessionFrom)
    .finally(() => {
      refreshInFlight = null
    })
  return refreshInFlight
}

const baseClient = createAuthenticatedClient({
  store: panelSessionStore,
  refresh: requestPanelRefresh,
  onSessionLost: (reason) => {
    goToLogin(loginPathFor(reason, undefined, PANEL_LOGIN_PATH))
  },
})

function countingContact<TArgs extends unknown[], TResult>(
  send: (...args: TArgs) => Promise<TResult>,
) {
  return async (...args: TArgs) => {
    const result = await send(...args)
    recordContact()
    return result
  }
}

/** Requests of the panel. Every answered one postpones the closing for inactivity. */
export const panelClient: AuthenticatedClient = {
  ...baseClient,
  request: async <T>(path: string, init?: ApiRequestInit) => {
    const result = await baseClient.request<T>(path, init)
    recordContact()
    return result
  },
  download: countingContact(baseClient.download),
}

export const requirePanelSession = createSessionGuard(panelClient, PANEL_LOGIN_PATH)

/** Loader of `/admin/login`: whoever is already signed in goes straight to the hotels. */
export const redirectSignedInPanelUser = createSignedInRedirect({
  client: panelClient,
  store: panelSessionStore,
  homePathOf: () => PANEL_HOME_PATH,
})

/** Renews the session because the person asked to stay. Rejects if the API already closed it. */
export async function keepPanelSessionAlive(): Promise<void> {
  const session = await requestPanelRefresh()
  // The person may have signed out while the request was on its way.
  if (panelSessionStore.getSession() !== null) panelSessionStore.setSession(session)
}

/** Forgets the session in this tab and explains why at the login. */
export function endPanelSession() {
  panelSessionStore.clear()
  goToLogin(loginPathFor('sesion-expirada', undefined, PANEL_LOGIN_PATH))
}

/** Ends the session. Even if the request fails the person must leave, so it always clears it. */
export async function logoutPanelUser(): Promise<void> {
  try {
    await baseClient.request<undefined>(`${API}/auth/logout`, {
      method: 'POST',
      credentials: 'include',
    })
  } catch {
    // The session ends locally anyway; the API expires it on its own.
  } finally {
    panelSessionStore.clear()
    goToLogin(PANEL_LOGIN_PATH)
  }
}

// --- Login ---

/** What follows the password: the panel, the 6-digit code, or setting the second factor up. */
export type PanelLoginResult =
  | { status: 'authenticated' }
  | { status: 'mfa_required'; mfaToken: string }
  | { status: 'mfa_setup_required'; setupToken: string }

export async function loginPanelUser(credentials: {
  email: string
  password: string
}): Promise<PanelLoginResult> {
  const response = await apiRequest<LoginResponse>(`${API}/auth/login`, {
    method: 'POST',
    credentials: 'include',
    body: credentials,
  })
  if (response.status === 'mfa_required') {
    return { status: 'mfa_required', mfaToken: response.mfa_token }
  }
  if (response.status === 'mfa_setup_required') {
    return { status: 'mfa_setup_required', setupToken: response.setup_token }
  }
  openSession(response)
  return { status: 'authenticated' }
}

export async function verifyPanelCode(mfaToken: string, code: string): Promise<void> {
  openSession(
    await apiRequest<PanelSessionResponse>(`${API}/auth/mfa`, {
      method: 'POST',
      credentials: 'include',
      body: { mfa_token: mfaToken, code },
    }),
  )
}

// --- Second factor ---

export interface MfaSetupData {
  secret: string
  otpauth_uri: string
}

/** With the session of the panel or, during the login, with the temporary setup token. */
function requestMfa<T>(path: string, setupToken: string | null, body?: unknown): Promise<T> {
  const init: ApiRequestInit = { method: 'POST', credentials: 'include', body }
  return setupToken === null
    ? panelClient.request<T>(`${API}/mfa/${path}`, init)
    : apiRequest<T>(`${API}/mfa/${path}`, {
        ...init,
        headers: { Authorization: `Bearer ${setupToken}` },
      })
}

function updateMfaEnabled(enabled: boolean) {
  const session = panelSessionStore.getSession()
  if (session === null) return
  panelSessionStore.setSession({ ...session, user: { ...session.user, mfa_enabled: enabled } })
}

export function startPanelMfaSetup(setupToken: string | null = null): Promise<MfaSetupData> {
  return requestMfa<MfaSetupData>('configurar', setupToken)
}

/** Turns the second factor on; during the login it also opens the session. */
export async function activatePanelMfa(code: string, setupToken: string | null = null): Promise<void> {
  const { session } = await requestMfa<{ session: PanelSessionResponse | null }>(
    'activar',
    setupToken,
    { code },
  )
  if (session === null) updateMfaEnabled(true)
  else openSession(session)
}

export async function disablePanelMfa(password: string, code: string): Promise<void> {
  await requestMfa<undefined>('desactivar', null, { password, code })
  updateMfaEnabled(false)
}
