import type { HotelModule } from '../shared/auth'

/** Modules each private path needs: the router and the menu both read it, so they cannot drift. */
export const PATH_MODULES = {
  '/': ['dashboard', 'reservations'],
  '/disponibilidad': ['reservations'],
  '/reservaciones': ['reservations'],
  '/habitaciones': ['front_desk'],
  '/limpieza': ['front_desk'],
  '/caja': ['cash_register'],
  '/mantenimiento': ['front_desk'],
  '/reportes': ['reports'],
  '/configuracion': ['configuration'],
  '/config/usuarios': ['users'],
  '/mis-tareas': ['housekeeping'],
  '/pendientes': ['housekeeping'],
  '/reportar-falla': ['housekeeping'],
  '/notificaciones': ['housekeeping'],
} as const satisfies Record<string, readonly HotelModule[]>

export type PrivatePath = keyof typeof PATH_MODULES

/** What a private route declares (as `handle.access`): the user needs ANY of these modules. */
export interface RouteAccess {
  modules: readonly HotelModule[]
}

export function accessFor(path: PrivatePath): { access: RouteAccess } {
  return { access: { modules: PATH_MODULES[path] } }
}
