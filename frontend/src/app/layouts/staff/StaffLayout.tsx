import { useState } from 'react'
import { Outlet } from 'react-router'
import { BellOff } from 'lucide-react'

import { hotelSessionStore, logoutHotelUser, useSession } from '../../../shared/auth'
import {
  EmptyState,
  SidePanel,
  useIsDesktop,
  useToast,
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
  const { notify } = useToast()
  const [notificationsOpen, setNotificationsOpen] = useState(false)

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
          <CashShiftIndicator
            shift={shellData.cashShift}
            timeZone={user.hotel_timezone}
            onOpenShift={() => {
              notify({
                title: 'Apertura de turno',
                description: 'Podrás abrir tu turno cuando el módulo de caja esté disponible.',
                tone: 'info',
              })
            }}
          />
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
