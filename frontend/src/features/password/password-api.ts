import { apiRequest } from '../../shared/api'

export type AuthTokenPurpose = 'password_reset' | 'account_setup'

/** Who a link is for, in the hotels app and in the StaySync panel. */
export interface LinkSummary {
  purpose: AuthTokenPurpose
  user_full_name: string
  email: string
}

/** `GET /api/auth/password/token/{token}`. */
export interface AuthTokenSummary extends LinkSummary {
  hotel_name: string
}

/** Public endpoints: there is no session yet, so they use the plain client. */
export function requestPasswordReset(email: string): Promise<unknown> {
  return apiRequest('/auth/password/forgot', { method: 'POST', body: { email } })
}

export function fetchAuthTokenSummary(token: string, signal?: AbortSignal): Promise<AuthTokenSummary> {
  return apiRequest<AuthTokenSummary>(`/auth/password/token/${encodeURIComponent(token)}`, { signal })
}

export function resetPassword(token: string, password: string): Promise<undefined> {
  return apiRequest<undefined>('/auth/password/reset', { method: 'POST', body: { token, password } })
}
