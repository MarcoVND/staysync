import { redirect } from 'react-router'

import type { AuthenticatedClient } from './authenticated-client'
import type { SessionStore } from './session-store'

export const LOGIN_PATH = '/login'
/** Query parameter of `/login` with the private path the user was trying to open. */
export const RETURN_TO_PARAM = 'volver'

export function loginPathFor(
  reason: string | undefined,
  returnTo?: string,
  loginPath: string = LOGIN_PATH,
): string {
  const query = new URLSearchParams()
  if (reason !== undefined) query.set('motivo', reason)
  if (returnTo !== undefined && returnTo !== '/') query.set(RETURN_TO_PARAM, returnTo)
  const search = query.toString()
  return search === '' ? loginPath : `${loginPath}?${search}`
}

/**
 * Route loader for private routes: restores the session from the refresh cookie BEFORE any private
 * page renders (the router shows the route's loading state meanwhile) or goes to the login, which
 * remembers the requested path so it can return there after signing in.
 *
 * On opening the app a missing or expired refresh cookie look the same, and most of the time the
 * person simply has not signed in, so the login shows no «Tu sesión expiró» notice. That notice is
 * for a session lost while in use (the authenticated client sends it). A suspended hotel is always
 * reported. `loginPath` is the login of the app the guard protects (hotels by default).
 */
export function createSessionGuard(
  client: Pick<AuthenticatedClient, 'restoreSession'>,
  loginPath: string = LOGIN_PATH,
) {
  return async function requireSession({ request }: { request?: Request } = {}): Promise<null> {
    const result = await client.restoreSession()
    if (!result.restored) {
      const requestedPath = request === undefined ? undefined : new URL(request.url).pathname
      const reason = result.reason === 'hotel-suspendido' ? result.reason : undefined
      throw redirect(loginPathFor(reason, requestedPath, loginPath))
    }
    return null
  }
}

interface SignedInRedirectOptions<TUser> {
  client: Pick<AuthenticatedClient, 'restoreSession'>
  store: Pick<SessionStore<TUser>, 'getSession'>
  homePathOf: (user: TUser) => string
}

/**
 * Loader of the login page: a user with an open session (or a valid refresh cookie) never sees the
 * form, it goes to its home. With a `motivo` the session was just lost, so it is not restored.
 */
export function createSignedInRedirect<TUser>(options: SignedInRedirectOptions<TUser>) {
  const { client, store, homePathOf } = options
  return async function redirectSignedIn({ request }: { request: Request }): Promise<null> {
    const hasReason = new URL(request.url).searchParams.has('motivo')
    if (store.getSession() === null && !hasReason) {
      try {
        await client.restoreSession()
      } catch {
        // Offline or the API is down: show the form; signing in will report the problem.
      }
    }
    const session = store.getSession()
    if (session !== null) throw redirect(homePathOf(session.user))
    return null
  }
}
