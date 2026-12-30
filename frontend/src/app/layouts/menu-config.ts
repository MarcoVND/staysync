import {
  BedDouble,
  Bell,
  CalendarCheck,
  CalendarSearch,
  ChartColumn,
  ClipboardList,
  Contact,
  Clock,
  House,
  Settings,
  Sparkles,
  Users,
  TriangleAlert,
  Wallet,
  Wrench,
  type LucideIcon,
} from 'lucide-react'

import { canAny, ROLE_LABELS, type HotelRole } from '../../shared/auth'
import { PATH_MODULES, type PrivatePath } from '../route-access'

export { ROLE_LABELS }
export type { HotelRole }

/** What the navigation components need to draw an entry, whatever app it belongs to. */
export interface NavigationItem {
  id: string
  /** Text shown in the side navigation and the «Más» menu. */
  label: string
  /** Text under the icon of the bottom bar, when `label` does not fit in 360 px. */
  compactLabel?: string
  path: string
  icon: LucideIcon
  /** Appears directly in the bottom bar of the phone; the rest go under «Más». */
  inBottomBar?: boolean
}

export interface MenuItem extends NavigationItem {
  /** Its modules come from `PATH_MODULES`: the item shows only to roles that can open the path. */
  path: PrivatePath
}

export const STAFF_MENU: readonly MenuItem[] = [
  { id: 'home', label: 'Inicio', path: '/', icon: House, inBottomBar: true },
  { id: 'availability', label: 'Disponibilidad', path: '/disponibilidad', icon: CalendarSearch },
  { id: 'reservations', label: 'Reservaciones', compactLabel: 'Reservas', path: '/reservaciones', icon: CalendarCheck, inBottomBar: true },
  { id: 'guests', label: 'Huéspedes', path: '/huespedes', icon: Contact },
  { id: 'rooms', label: 'Habitaciones', path: '/habitaciones', icon: BedDouble, inBottomBar: true },
  { id: 'cleaning', label: 'Limpieza', path: '/limpieza', icon: Sparkles },
  { id: 'cash', label: 'Caja', path: '/caja', icon: Wallet, inBottomBar: true },
  { id: 'maintenance', label: 'Mantenimiento', path: '/mantenimiento', icon: Wrench },
  { id: 'reports', label: 'Reportes', path: '/reportes', icon: ChartColumn },
  { id: 'settings', label: 'Configuración', path: '/configuracion', icon: Settings },
  { id: 'users', label: 'Usuarios', path: '/config/usuarios', icon: Users },
]

export const HOUSEKEEPING_MENU: readonly MenuItem[] = [
  { id: 'my-tasks', label: 'Mis tareas', path: '/mis-tareas', icon: ClipboardList, inBottomBar: true },
  { id: 'pending-tasks', label: 'Pendientes', path: '/pendientes', icon: Clock, inBottomBar: true },
  { id: 'report-issue', label: 'Reportar falla', path: '/reportar-falla', icon: TriangleAlert, inBottomBar: true },
  { id: 'notifications', label: 'Notificaciones', path: '/notificaciones', icon: Bell, inBottomBar: true },
]

export function menuItemsForRole(menu: readonly MenuItem[], role: HotelRole): MenuItem[] {
  return menu.filter((item) => canAny(role, PATH_MODULES[item.path]))
}
