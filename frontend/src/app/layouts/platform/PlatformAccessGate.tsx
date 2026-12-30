import { Outlet, useMatches } from 'react-router'

import { ForbiddenScreen } from '../../../features/system/system-screens'
import { PANEL_HOME_PATH, panelSessionStore, useSession } from '../../../shared/auth'
import { platformRoleCanOpen, type PlatformAccess } from '../../platform-access'

/** Wraps every page of the panel. A page that declares no access is denied. */
export function Component() {
  const session = useSession(panelSessionStore)
  const handle = useMatches().at(-1)?.handle as { platformAccess?: PlatformAccess } | undefined
  if (session === null) return null

  const access = handle?.platformAccess
  if (access === undefined || !platformRoleCanOpen(session.user.role, access)) {
    return <ForbiddenScreen homePath={PANEL_HOME_PATH} contact="a un super admin" />
  }
  return <Outlet />
}
