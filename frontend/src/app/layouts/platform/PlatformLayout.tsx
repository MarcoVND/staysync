import { Outlet } from 'react-router'

import { IdleSessionWarning } from '../../../features/platform/IdleSessionWarning'
import { usePlatformTheme } from '../../../features/platform/use-platform-theme'
import {
  logoutPanelUser,
  PANEL_ROLE_LABELS,
  panelSessionStore,
  useSession,
} from '../../../shared/auth'
import { OfflineBanner } from '../../../shared/connectivity'
import { useIsDesktop } from '../../../shared/design-system'
import { PLATFORM_ACCOUNT_PATH, platformMenuFor } from '../../platform-access'
import { UserMenu } from '../parts/UserMenu'
import { StaffShell } from '../staff/StaffShell'

/** «StaySync Admin»: the frame of the staff app with the menu, session and accent of the panel. */
export function Component() {
  usePlatformTheme()
  const session = useSession(panelSessionStore)
  const isDesktop = useIsDesktop()
  if (session === null) return null
  const { user } = session

  return (
    <>
      <OfflineBanner />
      <StaffShell
        navigation={isDesktop ? 'sidebar' : 'bottom-bar'}
        menuItems={platformMenuFor(user.role)}
        brand="StaySync Admin"
        hotelName={isDesktop ? 'Panel de administración' : 'StaySync Admin'}
        locationSelector={null}
        cashShift={null}
        notifications={null}
        userMenu={
          <UserMenu
            fullName={user.full_name}
            roleLabel={PANEL_ROLE_LABELS[user.role]}
            accountPath={PLATFORM_ACCOUNT_PATH}
            onLogout={() => void logoutPanelUser()}
          />
        }
      >
        <Outlet />
      </StaffShell>
      <IdleSessionWarning />
    </>
  )
}
