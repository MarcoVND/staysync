import { useState } from 'react'
import { Outlet } from 'react-router'
import { BellOff } from 'lucide-react'

import { OpenShiftDialog } from '../../../features/cash/OpenShiftDialog'
import { useCurrentShift } from '../../../features/cash/use-current-shift'
import { hotelSessionStore, logoutHotelUser, useCan, useSession } from '../../../shared/auth'
import {
  EmptyState,
  SidePanel,
  useIsDesktop,
} from '../../../shared/design-system'
import { menuItemsForRole, ROLE_LABELS, STAFF_MENU } from '../menu-config'
import { CashShiftIndicator } from '../parts/CashShiftIndicator'
import { LocationSelector } from '../parts/LocationSelector'
import { NotificationBell } from '../parts/NotificationBell'
import { UserMenu } from '../parts/UserMenu'
import { useShellData } from '../shell-data'
import { StaffShell } from './StaffShell'

/** Layout of manager and receptionist: navigation by role and the top bar wired to the session. */
export function StaffLayout() {
  const session = useSession(hotelSessionStore)
  const isDesktop = useIsDesktop()
  const shellData = useShellData()
  const can = useCan()
  const currentShift = useCurrentShift()
  const [notificationsOpen, setNotificationsOpen] = useState(false)
  const [openShiftOpen, setOpenShiftOpen] = useState(false)

  if (session === null) return null
  const { user } = session

  return (
    <>
      <StaffShell
        navigation={isDesktop ? 'sidebar' : 'bottom-bar'}
        menuItems={menuItemsForRole(STAFF_MENU, user.role)}
        hotelName={user.hotel_name}
        locationSelector={
          <LocationSelector
            locations={shellData.locations}
            selectedLocationId={shellData.selectedLocationId}
            onSelectLocation={shellData.onSelectLocation}
          />
        }
        cashShift={
          can('cash_register') && !currentShift.isPending ? (
            <CashShiftIndicator
              shift={
                currentShift.data
                  ? {
                      openedAt: currentShift.data.opened_at,
                      openingFloat: currentShift.data.opening_float,
                    }
                  : null
              }
              timeZone={user.hotel_timezone}
              onOpenShift={() => {
                setOpenShiftOpen(true)
              }}
            />
          ) : null
        }
        notifications={
          <NotificationBell
            unreadCount={shellData.unreadNotificationCount}
            onClick={() => {
              setNotificationsOpen(true)
            }}
          />
        }
        userMenu={
          <UserMenu
            fullName={user.full_name}
            roleLabel={ROLE_LABELS[user.role]}
            onLogout={() => void logoutHotelUser()}
          />
        }
      >
        <Outlet />
      </StaffShell>
      <OpenShiftDialog
        open={openShiftOpen}
        onOpenChange={setOpenShiftOpen}
        selectedLocationId={shellData.selectedLocationId}
        userLocationId={user.location_id}
      />
      <SidePanel open={notificationsOpen} onOpenChange={setNotificationsOpen} title="Notificaciones">
        <EmptyState
          icon={BellOff}
          title="Sin notificaciones"
          description="Cuando haya avisos para ti, los verás aquí."
        />
      </SidePanel>
    </>
  )
}
