/**
 * The ONE permission matrix of the hotel app. `backend/tests/fixtures/role-access.json` holds the
 * same matrix as the API's `ROLE_ACCESS`; `permissions.test.ts` fails if the two ever differ.
 * Menus, route guards and conditional UI all ask `can(role, module)`: nothing else may check roles.
 */
export type HotelRole = 'manager' | 'receptionist' | 'housekeeping'

/** How each role is called on screen. */
export const ROLE_LABELS: Readonly<Record<HotelRole, string>> = {
  manager: 'Gerente',
  receptionist: 'Recepcionista',
  housekeeping: 'Personal de limpieza',
}

export type HotelModule =
  | 'dashboard'
  | 'reservations'
  | 'front_desk'
  | 'cash_register'
  | 'housekeeping'
  | 'reports'
  | 'configuration'
  | 'users'
  | 'locations'
  | 'room_types'
  | 'rooms'
  | 'seasons'
  | 'policies'
  | 'extra_charges'

export const ROLE_MODULES: Readonly<Record<HotelRole, readonly HotelModule[]>> = {
  manager: [
    'dashboard',
    'reservations',
    'front_desk',
    'cash_register',
    'housekeeping',
    'reports',
    'configuration',
    'users',
    'locations',
    'room_types',
    'rooms',
    'seasons',
    'policies',
    'extra_charges',
  ],
  receptionist: [
    'dashboard',
    'reservations',
    'front_desk',
    'cash_register',
    'housekeeping',
    'locations',
    'room_types',
    'rooms',
    'seasons',
    'policies',
    'extra_charges',
  ],
  housekeeping: ['housekeeping', 'locations', 'rooms'],
}

/** Where each role lands after the login (and when it opens `/`). */
export const HOME_PATHS: Readonly<Record<HotelRole, string>> = {
  manager: '/',
  receptionist: '/',
  housekeeping: '/mis-tareas',
}

export function can(role: HotelRole, module: HotelModule): boolean {
  return ROLE_MODULES[role].includes(module)
}

/** True if the role can open at least one of the modules (a screen shared by several modules). */
export function canAny(role: HotelRole, modules: readonly HotelModule[]): boolean {
  return modules.some((module) => can(role, module))
}

export function homePathFor(role: HotelRole): string {
  return HOME_PATHS[role]
}
