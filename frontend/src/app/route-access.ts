import { canAny, type HotelModule, type HotelRole } from '../shared/auth'

/** Modules each private path needs: the router and the menu both read it, so they cannot drift. */
export const PATH_MODULES = {
  '/': ['dashboard'],
  '/disponibilidad': ['reservations'],
  '/reservaciones': ['reservations'],
  '/reservaciones/nueva': ['reservations'],
  '/reservaciones/:id': ['reservations'],
  '/reservaciones/:id/editar': ['reservations'],
  '/reservaciones/:id/reprogramar': ['reservations'],
  '/reservaciones/:id/check-in': ['reservations'],
  '/reservaciones/:id/check-out': ['reservations'],
  '/huespedes': ['reservations'],
  '/huespedes/:id': ['reservations'],
  // The room board: the front desk, and the cleaning staff through the read-only room catalog (`rooms`).
  '/habitaciones': ['front_desk', 'rooms'],
  '/limpieza': ['front_desk'],
  '/caja': ['cash_register'],
  '/caja/cortes': ['cash_register'],
  '/comprobantes/:id': ['cash_register'],
  '/mantenimiento': ['front_desk'],
  '/reportes': ['reports'],
  '/configuracion': ['configuration'],
  '/config/locaciones': ['configuration'],
  '/config/tipos': ['configuration'],
  '/config/habitaciones': ['configuration'],
  '/config/temporadas': ['configuration'],
  '/config/politicas': ['configuration'],
  '/config/cargos-extra': ['configuration'],
  '/config/usuarios': ['users'],
  '/config/usuarios/:id': ['users'],
  '/mis-tareas': ['housekeeping'],
  '/pendientes': ['housekeeping'],
  '/reportar-falla': ['housekeeping'],
  '/notificaciones': ['housekeeping'],
} as const satisfies Record<string, readonly HotelModule[]>

export type PrivatePath = keyof typeof PATH_MODULES

/** The page of the signed-in user (HU-44): every hotel role opens it, so it needs no module. */
export const ACCOUNT_PATH = '/mi-cuenta'

/**
 * What a private route declares (as `handle.access`): the user needs ANY of these modules, or the
 * page is for every signed-in role.
 */
export type RouteAccess = { modules: readonly HotelModule[] } | { anyRole: true }

export function accessFor(path: PrivatePath): { access: RouteAccess } {
  return { access: { modules: PATH_MODULES[path] } }
}

export function accessForAnyRole(): { access: RouteAccess } {
  return { access: { anyRole: true } }
}

export function roleCanOpen(role: HotelRole, access: RouteAccess): boolean {
  return 'anyRole' in access || canAny(role, access.modules)
}
