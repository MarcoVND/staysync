import {
  BedDouble,
  Bell,
  CalendarCheck,
  CalendarSearch,
  ChartColumn,
  ClipboardList,
  Clock,
  House,
  Settings,
  Sparkles,
  TriangleAlert,
  Wallet,
  Wrench,
  type LucideIcon,
} from 'lucide-react'

import type { HotelUser } from '../../shared/auth'

export type HotelRole = HotelUser['role']

export interface MenuItem {
  id: string
  /** Text shown in the side navigation and the «Más» menu. */
  label: string
  /** Text under the icon of the bottom bar, when `label` does not fit in 360 px. */
  compactLabel?: string
  path: string
  icon: LucideIcon
  /**
   * Roles that see this item. The full permission matrix (and the 403 for URLs) is TEC-05; this only
   * decides which links the menu shows.
   */
  allowedRoles: readonly HotelRole[]
  /** Appears directly in the bottom bar of the phone; the rest go under «Más». */
  inBottomBar?: boolean
}

const MANAGER_AND_RECEPTIONIST: readonly HotelRole[] = ['manager', 'receptionist']
const MANAGER_ONLY: readonly HotelRole[] = ['manager']

export const STAFF_MENU: readonly MenuItem[] = [
  { id: 'home', label: 'Inicio', path: '/', icon: House, allowedRoles: MANAGER_AND_RECEPTIONIST, inBottomBar: true },
  { id: 'availability', label: 'Disponibilidad', path: '/disponibilidad', icon: CalendarSearch, allowedRoles: MANAGER_AND_RECEPTIONIST },
  { id: 'reservations', label: 'Reservaciones', compactLabel: 'Reservas', path: '/reservaciones', icon: CalendarCheck, allowedRoles: MANAGER_AND_RECEPTIONIST, inBottomBar: true },
  { id: 'rooms', label: 'Habitaciones', path: '/habitaciones', icon: BedDouble, allowedRoles: MANAGER_AND_RECEPTIONIST, inBottomBar: true },
  { id: 'cleaning', label: 'Limpieza', path: '/limpieza', icon: Sparkles, allowedRoles: MANAGER_AND_RECEPTIONIST },
  { id: 'cash', label: 'Caja', path: '/caja', icon: Wallet, allowedRoles: MANAGER_AND_RECEPTIONIST, inBottomBar: true },
  { id: 'maintenance', label: 'Mantenimiento', path: '/mantenimiento', icon: Wrench, allowedRoles: MANAGER_AND_RECEPTIONIST },
  { id: 'reports', label: 'Reportes', path: '/reportes', icon: ChartColumn, allowedRoles: MANAGER_ONLY },
  { id: 'settings', label: 'Configuración', path: '/configuracion', icon: Settings, allowedRoles: MANAGER_ONLY },
]

export const HOUSEKEEPING_MENU: readonly MenuItem[] = [
  { id: 'my-tasks', label: 'Mis tareas', path: '/mis-tareas', icon: ClipboardList, allowedRoles: ['housekeeping'], inBottomBar: true },
  { id: 'pending-tasks', label: 'Pendientes', path: '/pendientes', icon: Clock, allowedRoles: ['housekeeping'], inBottomBar: true },
  { id: 'report-issue', label: 'Reportar falla', path: '/reportar-falla', icon: TriangleAlert, allowedRoles: ['housekeeping'], inBottomBar: true },
  { id: 'notifications', label: 'Notificaciones', path: '/notificaciones', icon: Bell, allowedRoles: ['housekeeping'], inBottomBar: true },
]

export const ROLE_LABELS: Record<HotelRole, string> = {
  manager: 'Gerente',
  receptionist: 'Recepcionista',
  housekeeping: 'Personal de limpieza',
}

export function menuItemsForRole(menu: readonly MenuItem[], role: HotelRole): MenuItem[] {
  return menu.filter((item) => item.allowedRoles.includes(role))
}
