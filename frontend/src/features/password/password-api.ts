import { apiRequest } from '../../shared/api'

export type AuthTokenPurpose = 'password_reset' | 'account_setup'

/** `GET /api/auth/password/token/{token}`: who the link is for. */
export interface AuthTokenSummary {
  purpose: AuthTokenPurpose
  hotel_name: string
  user_full_name: string
  email: string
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
