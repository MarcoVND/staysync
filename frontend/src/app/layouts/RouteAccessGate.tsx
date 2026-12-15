import { Navigate, Outlet, useLocation, useMatches } from 'react-router'

import { ForbiddenScreen } from '../../features/system/system-screens'
import { homePathFor, hotelSessionStore, useSession } from '../../shared/auth'
import { roleCanOpen, type RouteAccess } from '../route-access'

function declaredAccess(matches: ReturnType<typeof useMatches>): RouteAccess | undefined {
  const handle = matches.at(-1)?.handle as { access?: RouteAccess } | undefined
  return handle?.access
}

/**
 * Wraps every private page. The page declares the modules it needs (`handle.access`); if the role of
 * the session has none of them, the 403 screen replaces the page (inside the layout, no redirect).
 * A page that declares nothing is denied: forgetting the declaration can never open a page.
 */
export function Component() {
  const session = useSession(hotelSessionStore)
  const matches = useMatches()
  const { pathname } = useLocation()
  if (session === null) return null

  const { role } = session.user
  const homePath = homePathFor(role)
  // The landing page `/` sends each role to its own home (limpieza goes to /mis-tareas).
  if (pathname === '/' && homePath !== '/') return <Navigate to={homePath} replace />

  const access = declaredAccess(matches)
  if (access === undefined || !roleCanOpen(role, access)) {
    return <ForbiddenScreen homePath={homePath} />
  }
  return <Outlet />
}
