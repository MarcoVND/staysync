import { PATH_MODULES } from '../../app/route-access'
import { canAny, homePathFor, type HotelRole } from '../../shared/auth'

/**
 * Where to go after signing in: the private page the user was trying to open when the guard sent
 * them to the login, if it exists and their role can open it; otherwise the home of the role.
 * `requestedPath` comes from the URL, so anything that is not a known private path is ignored.
 */
export function postLoginPath(role: HotelRole, requestedPath: string | null): string {
  if (requestedPath !== null && Object.hasOwn(PATH_MODULES, requestedPath)) {
    const modules = PATH_MODULES[requestedPath as keyof typeof PATH_MODULES]
    if (canAny(role, modules)) return requestedPath
  }
  return homePathFor(role)
}
