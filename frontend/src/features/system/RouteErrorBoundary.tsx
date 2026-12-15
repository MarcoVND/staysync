import { isRouteErrorResponse, useNavigate, useRouteError } from 'react-router'

import { ApiError, isConnectionError } from '../../shared/api'
import { hotelSessionStore, homePathFor, useSession } from '../../shared/auth'
import {
  ForbiddenScreen,
  NotFoundScreen,
  OfflineScreen,
  UnexpectedErrorScreen,
} from './system-screens'

const FORBIDDEN = 403
const NOT_FOUND = 404

function statusOf(error: unknown): number | null {
  if (isRouteErrorResponse(error)) return error.status
  if (error instanceof ApiError) return error.status
  return null
}

/**
 * `ErrorBoundary` of the routes: whatever a loader, a lazy chunk or a render throws ends in one of
 * the system screens instead of the router's default one. Retrying reloads the current address.
 */
export function RouteErrorBoundary() {
  const error = useRouteError()
  const navigate = useNavigate()
  const session = useSession(hotelSessionStore)
  const homePath = session === null ? '/' : homePathFor(session.user.role)
  const retry = () => void navigate(0)

  const status = statusOf(error)
  if (status === FORBIDDEN) return <ForbiddenScreen homePath={homePath} />
  if (status === NOT_FOUND) return <NotFoundScreen homePath={homePath} />
  if (isConnectionError(error)) return <OfflineScreen onRetry={retry} homePath={homePath} />
  return <UnexpectedErrorScreen onRetry={retry} homePath={homePath} />
}

/** Same as `RouteErrorBoundary` for routes outside the private layout, which has no `<main>`. */
export function StandaloneRouteErrorBoundary() {
  return (
    <main>
      <RouteErrorBoundary />
    </main>
  )
}
