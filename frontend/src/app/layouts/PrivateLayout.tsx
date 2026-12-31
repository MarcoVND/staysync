import { hotelSessionStore, useSession } from '../../shared/auth'
import { OfflineBanner } from '../../shared/connectivity'
import { PushSync } from '../../shared/push'
import { RealtimeProvider } from '../../shared/realtime'
import { HousekeepingLayout } from './housekeeping/HousekeepingLayout'
import { StaffLayout } from './staff/StaffLayout'

/**
 * Chooses the layout of every private route from the role of the session.
 *
 * It is also the authenticated shell: it opens the realtime channel (screens refresh by themselves),
 * keeps the pushes of this browser tied to the user and shows the notice while the browser has no internet.
 */
export function Component() {
  const session = useSession(hotelSessionStore)
  if (session === null) return null
  return (
    <RealtimeProvider>
      <PushSync />
      <OfflineBanner />
      {session.user.role === 'housekeeping' ? <HousekeepingLayout /> : <StaffLayout />}
    </RealtimeProvider>
  )
}
