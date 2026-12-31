import { Outlet } from 'react-router'

import { useLatestNotifications } from '../../../features/notifications/use-notifications'
import { hotelSessionStore, logoutHotelUser, useSession } from '../../../shared/auth'
import { HOUSEKEEPING_MENU, menuItemsForRole, ROLE_LABELS } from '../menu-config'
import { UserMenu } from '../parts/UserMenu'
import { useShellData } from '../shell-data'
import { HousekeepingShell } from './HousekeepingShell'

/** Layout of the cleaning staff, wired to the session. */
export function HousekeepingLayout() {
  const session = useSession(hotelSessionStore)
  const { assignedLocationName } = useShellData()
  const notifications = useLatestNotifications()

  if (session === null) return null
  const { user } = session

  return (
    <HousekeepingShell
      menuItems={menuItemsForRole(HOUSEKEEPING_MENU, user.role)}
      locationName={assignedLocationName}
      unreadNotifications={notifications.data?.unread_count ?? 0}
      userMenu={
        <UserMenu
          size="lg"
          fullName={user.full_name}
          roleLabel={ROLE_LABELS[user.role]}
          onLogout={() => void logoutHotelUser()}
        />
      }
    >
      <Outlet />
    </HousekeepingShell>
  )
}
