import { hotelSessionStore, useSession } from '../../shared/auth'
import { HousekeepingLayout } from './housekeeping/HousekeepingLayout'
import { StaffLayout } from './staff/StaffLayout'

/** Chooses the layout of every private route from the role of the session. */
export function Component() {
  const session = useSession(hotelSessionStore)
  if (session === null) return null
  return session.user.role === 'housekeeping' ? <HousekeepingLayout /> : <StaffLayout />
}
