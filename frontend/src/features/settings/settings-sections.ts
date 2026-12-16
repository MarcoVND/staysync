import {
  BedDouble,
  CalendarRange,
  CircleDollarSign,
  LayoutList,
  MapPin,
  ScrollText,
  Users,
  type LucideIcon,
} from 'lucide-react'

import type { PrivatePath } from '../../app/route-access'

export interface SettingsSection {
  id: string
  title: string
  description: string
  icon: LucideIcon
  /** The screen of the section; `null` while it is not built (the card shows «Próximamente»). */
  path: PrivatePath | null
}

/**
 * The cards of the «Configuración» hub, in the order the manager sets a hotel up. A section gets its
 * `path` when its story ships: nothing else changes in the hub.
 */
export const SETTINGS_SECTIONS: readonly SettingsSection[] = [
  {
    id: 'locations',
    title: 'Locaciones',
    description: 'Las sedes del hotel: nombre y dirección.',
    icon: MapPin,
    path: '/config/locaciones',
  },
  {
    id: 'room-types',
    title: 'Tipos de habitación',
    description: 'Capacidad, precio base y costo por persona extra de cada tipo.',
    icon: LayoutList,
    path: '/config/tipos',
  },
  {
    id: 'rooms',
    title: 'Habitaciones',
    description: 'El inventario de cada locación y su tipo.',
    icon: BedDouble,
    path: '/config/habitaciones',
  },
  {
    id: 'seasons',
    title: 'Temporadas',
    description: 'Tarifas por rango de fechas.',
    icon: CalendarRange,
    path: '/config/temporadas',
  },
  {
    id: 'policies',
    title: 'Políticas',
    description: 'Anticipo, apartado, horarios y zona horaria.',
    icon: ScrollText,
    path: '/config/politicas',
  },
  {
    id: 'extra-charges',
    title: 'Cargos extra',
    description: 'Catálogo de cargos con su monto sugerido.',
    icon: CircleDollarSign,
    path: '/config/cargos-extra',
  },
  {
    id: 'users',
    title: 'Usuarios',
    description: 'Personal con acceso a StaySync y su rol.',
    icon: Users,
    path: '/config/usuarios',
  },
]
