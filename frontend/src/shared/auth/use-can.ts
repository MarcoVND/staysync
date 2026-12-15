import { hotelSessionStore } from './hotel-session'
import { can, type HotelModule } from './permissions'
import { useSession } from './use-session'

/** `can(module)` for the role of the current hotel session (false without a session). */
export function useCan(): (module: HotelModule) => boolean {
  const session = useSession(hotelSessionStore)
  return (module) => session !== null && can(session.user.role, module)
}
