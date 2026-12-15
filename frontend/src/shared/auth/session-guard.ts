import { redirect } from 'react-router'

import type { AuthenticatedClient } from './authenticated-client'

export const LOGIN_PATH = '/login'

export function loginPathFor(reason: string): string {
  return `${LOGIN_PATH}?motivo=${reason}`
}

/**
 * Route loader for private routes: restores the session from the refresh cookie BEFORE any private
 * page renders (the router shows the route's loading state meanwhile) or goes to the login.
 */
export function createSessionGuard(client: Pick<AuthenticatedClient, 'restoreSession'>) {
  return async function requireSession(): Promise<null> {
    const result = await client.restoreSession()
    if (!result.restored) throw redirect(loginPathFor(result.reason))
    return null
  }
}
